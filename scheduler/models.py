# Data classes for everything the scheduler works with: fixed commitments,
# weekly goals, scheduled sessions, and the general rules (constraints).
#
# Times are stored as "minutes after midnight" (so 9:30 AM is 570) and days are
# numbered 0 to 6, starting with Monday. Plain numbers keep the math simple.

from dataclasses import dataclass

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass
class FixedEvent:
    """Something that can't move, like a class, a shift, or a doctor's appointment."""
    name: str
    day: int
    start: int
    end: int
    id: int | None = None


@dataclass
class Goal:
    """Something I want to do a few times a week, like working out or reading."""
    name: str
    sessions_per_week: int
    duration: int                 # How long each session lasts, in minutes.
    earliest: int = 6 * 60        # A session can't start before this time.
    latest: int = 22 * 60         # A session must be finished by this time.
    priority: int = 3             # 1 is "nice to have", 5 is "must happen".
    id: int | None = None


@dataclass
class Session:
    """One scheduled block of time for a goal."""
    goal_name: str
    day: int
    start: int
    end: int
    status: str = "planned"       # Either "planned", "done", or "missed".
    keep: bool = False            # When true, replanning leaves this session where it is.


@dataclass
class Constraints:
    """General rules that apply to the whole week."""
    day_start: int = 7 * 60          # Nothing gets scheduled before this time.
    day_end: int = 22 * 60           # Nothing gets scheduled after this time.
    step: int = 30                   # Sessions may start every this many minutes.
    max_sessions_per_day: int = 3    # Don't pile too many goals onto one day.
    buffer: int = 15                 # Breathing room between back-to-back things.


def to_clock(minutes: int) -> str:
    """Turn minutes after midnight into a readable time like '9:30 AM'."""
    hour, minute = divmod(minutes, 60)
    suffix = "AM" if hour < 12 else "PM"
    hour = hour % 12 or 12
    return f"{hour}:{minute:02d} {suffix}"
