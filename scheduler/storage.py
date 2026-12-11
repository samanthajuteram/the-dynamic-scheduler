# Saves and loads everything from a small SQLite database file, so the
# schedule is still there the next time the app is opened.

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from scheduler.models import Constraints, FixedEvent, Goal, Session

DB_PATH = Path(__file__).resolve().parent.parent / "scheduler.db"


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    """Open the database and make sure all the tables exist."""
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY, name TEXT UNIQUE, sessions_per_week INTEGER,
            duration INTEGER, earliest INTEGER, latest INTEGER, priority INTEGER
        );
        CREATE TABLE IF NOT EXISTS fixed_events (
            id INTEGER PRIMARY KEY, name TEXT, day INTEGER, start INTEGER, "end" INTEGER
        );
        CREATE TABLE IF NOT EXISTS sessions (
            goal_name TEXT, day INTEGER, start INTEGER, "end" INTEGER, status TEXT
        );
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
    """)

    # Databases made before the "keep" option existed need that column added.
    columns = [row[1] for row in db.execute("PRAGMA table_info(sessions)")]
    if "keep" not in columns:
        db.execute("ALTER TABLE sessions ADD COLUMN keep INTEGER DEFAULT 0")
    return db


# Goals

def load_goals(db) -> list[Goal]:
    rows = db.execute(
        "SELECT name, sessions_per_week, duration, earliest, latest, priority, id FROM goals"
    ).fetchall()
    return [Goal(*row) for row in rows]


def save_goal(db, goal: Goal) -> None:
    """Add a goal, or update it if one with the same name already exists."""
    db.execute(
        """INSERT INTO goals (name, sessions_per_week, duration, earliest, latest, priority)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(name) DO UPDATE SET sessions_per_week = excluded.sessions_per_week,
               duration = excluded.duration, earliest = excluded.earliest,
               latest = excluded.latest, priority = excluded.priority""",
        (goal.name, goal.sessions_per_week, goal.duration, goal.earliest, goal.latest, goal.priority),
    )
    db.commit()


def delete_goal(db, goal_id: int) -> None:
    db.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
    db.commit()


# Fixed events

def load_fixed(db) -> list[FixedEvent]:
    rows = db.execute('SELECT name, day, start, "end", id FROM fixed_events ORDER BY day, start').fetchall()
    return [FixedEvent(*row) for row in rows]


def save_fixed(db, event: FixedEvent) -> None:
    db.execute(
        'INSERT INTO fixed_events (name, day, start, "end") VALUES (?, ?, ?, ?)',
        (event.name, event.day, event.start, event.end),
    )
    db.commit()


def replace_fixed(db, events: list[FixedEvent]) -> None:
    """Swap out the whole list of commitments, used after editing them in a table."""
    db.execute("DELETE FROM fixed_events")
    for event in events:
        save_fixed(db, event)


# Sessions (the whole week's schedule is saved at once, replacing the old one)

def load_sessions(db) -> list[Session]:
    rows = db.execute('SELECT goal_name, day, start, "end", status, keep FROM sessions ORDER BY day, start').fetchall()
    return [Session(name, day, start, end, status, bool(keep)) for name, day, start, end, status, keep in rows]


def save_sessions(db, sessions: list[Session]) -> None:
    db.execute("DELETE FROM sessions")
    db.executemany(
        'INSERT INTO sessions (goal_name, day, start, "end", status, keep) VALUES (?, ?, ?, ?, ?, ?)',
        [(s.goal_name, s.day, s.start, s.end, s.status, int(s.keep)) for s in sessions],
    )
    db.commit()


# Settings

def load_rules(db) -> Constraints:
    row = db.execute("SELECT value FROM settings WHERE key = 'rules'").fetchone()
    return Constraints(**json.loads(row[0])) if row else Constraints()


def save_rules(db, rules: Constraints) -> None:
    db.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES ('rules', ?)",
        (json.dumps(asdict(rules)),),
    )
    db.commit()
