# Tests for the scheduler. Run them with:  pytest

from scheduler.csp import solve
from scheduler.models import Constraints, FixedEvent, Goal, Session
from scheduler.suggest import plan_week, replan_week

RULES = Constraints(day_start=8 * 60, day_end=20 * 60, step=30, max_sessions_per_day=2, buffer=15)


def no_overlaps(sessions, fixed):
    """Check that nothing on the same day overlaps anything else."""
    blocks = [(s.day, s.start, s.end) for s in sessions] + [(e.day, e.start, e.end) for e in fixed]
    for i, (day, start, end) in enumerate(blocks):
        for other_day, other_start, other_end in blocks[i + 1:]:
            if day == other_day and start < other_end and other_start < end:
                return False
    return True


def test_every_session_gets_a_time():
    goals = [Goal("Workout", 3, 60), Goal("Reading", 4, 30)]
    fixed = [FixedEvent("Class", day, 9 * 60, 17 * 60) for day in range(5)]
    sessions = solve(goals, fixed, RULES)

    assert sessions is not None
    assert sum(s.goal_name == "Workout" for s in sessions) == 3
    assert sum(s.goal_name == "Reading" for s in sessions) == 4
    assert no_overlaps(sessions, fixed)


def test_one_session_per_goal_per_day():
    sessions = solve([Goal("Workout", 5, 60)], [], RULES)
    days = [s.day for s in sessions if s.goal_name == "Workout"]
    assert len(days) == len(set(days))


def test_impossible_week_returns_none():
    # Eight sessions of one goal can't fit, since it only gets one per day.
    assert solve([Goal("Workout", 8, 60)], [], RULES) is None


def test_low_priority_goal_is_trimmed_first():
    # Only 7 days × 2 sessions fit, and 16 are requested.
    goals = [Goal("Must", 7, 60, priority=5), Goal("Nice", 7, 60, priority=1), Goal("Extra", 2, 60, priority=2)]
    sessions, notes = plan_week(goals, [], RULES)
    assert sum(s.goal_name == "Must" for s in sessions) == 7
    assert notes


def test_replan_makes_up_missed_sessions():
    goals = [Goal("Workout", 3, 60)]
    week = [
        Session("Workout", 0, 8 * 60, 9 * 60, "done"),
        Session("Workout", 1, 8 * 60, 9 * 60, "planned"),  # Tuesday, never happened.
        Session("Workout", 4, 8 * 60, 9 * 60, "planned"),
    ]
    # It's Wednesday at noon.
    sessions, notes = replan_week(goals, [], week, RULES, today=2, now=12 * 60)

    assert [s.status for s in sessions if s.day == 1] == ["missed"]
    upcoming = [s for s in sessions if s.status == "planned"]
    assert len(upcoming) == 2
    assert all(s.day > 2 or s.start >= 12 * 60 for s in upcoming)


def test_replan_leaves_kept_sessions_alone():
    goals = [Goal("Workout", 3, 60)]
    week = [
        Session("Workout", 3, 18 * 60, 19 * 60, "planned", keep=True),   # Moved by hand to Thursday evening.
        Session("Workout", 4, 8 * 60, 9 * 60, "planned"),
    ]
    # It's Monday morning.
    sessions, _ = replan_week(goals, [], week, RULES, today=0, now=8 * 60)

    assert Session("Workout", 3, 18 * 60, 19 * 60, "planned", keep=True) in sessions
    assert len(sessions) == 3                                 # The kept one counts toward the goal.
    assert len({s.day for s in sessions}) == 3                # Still one workout per day.
    assert no_overlaps(sessions, [])
