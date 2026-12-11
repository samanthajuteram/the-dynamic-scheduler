# Scoring and makeup suggestions.
#
# The CSP solver only cares about what's allowed. This file decides what's nicer
# (spreading sessions across the week) and handles what to do when life gets in
# the way: replanning the rest of the week and, if everything truly can't fit,
# letting go of the least important sessions instead of giving up on the week.

from scheduler.models import DAYS, Constraints, FixedEvent, Goal, Session


def slot_score(goal: Goal, slot: tuple[int, int], load: dict[int, int]) -> int:
    """Lower is better. Prefer lighter days first, then earlier times within the goal's window."""
    day, start = slot
    return load.get(day, 0) * 10_000 + (start - goal.earliest)


def plan_with_fallback(goals, fixed, rules, needed, **options) -> tuple[list[Session], list[str]]:
    """
    Try to fit every needed session. If that's impossible, drop one session from the
    lowest priority goal and try again, until something works.
    Returns the sessions plus a list of notes about anything that had to be dropped.
    """
    # Imported here because csp.py also imports from this file.
    from scheduler.csp import solve

    needed = dict(needed)
    dropped: dict[str, int] = {}

    while True:
        sessions = solve(goals, fixed, rules, needed=needed, **options)
        if sessions is not None:
            break
        still_needed = [g for g in goals if needed.get(g.name, 0) > 0]
        if not still_needed:
            sessions = []
            break
        # Let go of the least important goal first. If two are tied, trim the one asking for more.
        victim = min(still_needed, key=lambda g: (g.priority, -needed[g.name]))
        needed[victim.name] -= 1
        dropped[victim.name] = dropped.get(victim.name, 0) + 1

    notes = [
        f"Couldn't fit {count} {name} session{'s' if count > 1 else ''} this week."
        for name, count in dropped.items()
    ]
    return sessions, notes


def plan_week(goals: list[Goal], fixed: list[FixedEvent], rules: Constraints):
    """Make a fresh plan for the whole week."""
    needed = {g.name: g.sessions_per_week for g in goals}
    return plan_with_fallback(goals, fixed, rules, needed)


def replan_week(
    goals: list[Goal],
    fixed: list[FixedEvent],
    sessions: list[Session],
    rules: Constraints,
    today: int,
    now: int,
):
    """
    Rebuild the rest of the week from right now. Finished sessions stay put, and so do
    upcoming sessions marked "keep". Anything in the past that wasn't finished counts as
    missed, and every goal gets as many new sessions as it still needs to hit its weekly target.
    """
    def is_over(s: Session) -> bool:
        return s.day < today or (s.day == today and s.end <= now)

    done = [s for s in sessions if s.status == "done"]
    kept = [s for s in sessions if s.keep and s.status == "planned" and not is_over(s)]

    # Unfinished sessions that are already over become history, marked as missed.
    history = []
    for s in sessions:
        if s.status != "done" and is_over(s):
            history.append(Session(s.goal_name, s.day, s.start, s.end, "missed"))

    # Done and kept sessions both count toward each goal, and both take up room in their day.
    settled = done + kept
    needed, taken_days, load = {}, {}, {}
    for goal in goals:
        mine = [s for s in settled if s.goal_name == goal.name]
        needed[goal.name] = max(0, goal.sessions_per_week - len(mine))
        taken_days[goal.name] = {s.day for s in mine}
    for s in settled:
        load[s.day] = load.get(s.day, 0) + 1

    # New sessions have to avoid the part of today that's already gone, and the kept sessions.
    blocked = [(today, 0, now)] + [(s.day, s.start, s.end) for s in kept]

    new_sessions, notes = plan_with_fallback(
        goals, fixed, rules, needed,
        days=range(today, 7),
        blocked=blocked,
        taken_days=taken_days,
        load=load,
    )

    missed = len(history)
    if missed:
        notes.insert(0, f"Moved {missed} missed session{'s' if missed > 1 else ''} into the rest of the week.")
    if today == 6 and any(needed.values()) and not new_sessions:
        notes.append(f"It's {DAYS[today]}, so there's not much week left. Fresh start tomorrow!")

    all_sessions = settled + history + new_sessions
    return sorted(all_sessions, key=lambda s: (s.day, s.start)), notes
