# The constraint satisfaction problem (CSP) solver.
#
# Variables:   every session that still needs a time, like "Workout #1" and "Workout #2".
# Domains:     every free (day, start time) where that session would fit.
# Constraints: sessions can't overlap each other, a goal gets at most one session
#              per day, and no day can have more than the daily session limit.
#
# The search is plain backtracking with two classic helpers:
#   - Minimum remaining values: always fill the session with the fewest options left,
#     because that's the one most likely to cause trouble.
#   - Forward checking: if any session runs out of options, back up right away
#     instead of continuing down a dead end.

from scheduler.availability import candidate_slots
from scheduler.models import Constraints, FixedEvent, Goal, Session
from scheduler.suggest import slot_score


def solve(
    goals: list[Goal],
    fixed: list[FixedEvent],
    rules: Constraints,
    needed: dict[str, int] | None = None,
    days=range(7),
    blocked: list[tuple[int, int, int]] = (),
    taken_days: dict[str, set[int]] | None = None,
    load: dict[int, int] | None = None,
    max_steps: int = 3000,
) -> list[Session] | None:
    """
    Find a time for every session that's needed, or return None if it can't be done.

    needed      how many sessions each goal still needs (defaults to the full weekly amount)
    blocked     extra (day, start, end) times to avoid, like the part of today that's already over
    taken_days  days a goal already has a session on, so it won't get a second one
    load        how many sessions each day already has
    """
    needed = needed or {g.name: g.sessions_per_week for g in goals}
    taken_days = taken_days or {}
    load = dict(load or {})

    # Gather everything that's already busy, grouped by day.
    busy_by_day: dict[int, list[tuple[int, int]]] = {}
    for event in fixed:
        busy_by_day.setdefault(event.day, []).append((event.start, event.end))
    for day, start, end in blocked:
        busy_by_day.setdefault(day, []).append((start, end))

    # Build one variable per session, and give each one its list of possible slots.
    variables = []
    domains = []
    for goal in goals:
        count = needed.get(goal.name, 0)
        open_days = [d for d in days if d not in taken_days.get(goal.name, set())]
        slots = candidate_slots(goal, open_days, busy_by_day, rules)
        usable_days = sorted({day for day, _ in slots})

        # Quick sanity check, so obviously impossible weeks fail fast.
        if count > len(usable_days):
            return None

        # A goal's sessions go in day order, so session #n has to leave enough days
        # before it for the earlier sessions and enough after it for the later ones.
        # For example, with 3 sessions and 7 free days, session #1 can't be on Sunday.
        for n in range(count):
            allowed = set(usable_days[n: len(usable_days) - (count - 1 - n)])
            variables.append((goal, n))
            domains.append([slot for slot in slots if slot[0] in allowed])
    room_left = sum(max(0, rules.max_sessions_per_day - load.get(d, 0)) for d in days)
    if len(variables) > room_left:
        return None

    assignment: dict[int, tuple[int, int]] = {}
    steps = 0

    def fits(var: int, day: int, start: int) -> bool:
        """Check whether giving this session this slot breaks any rule."""
        goal, number = variables[var]
        end = start + goal.duration

        if load.get(day, 0) >= rules.max_sessions_per_day:
            return False

        for other, (other_day, other_start) in assignment.items():
            other_goal, other_number = variables[other]

            # Sessions of the same goal go on different days. Keeping them in order
            # (session #1 before #2) also stops the search from trying the same
            # schedule over and over with the sessions just swapped around.
            if other_goal.name == goal.name:
                if other_number < number and other_day >= day:
                    return False
                if other_number > number and other_day <= day:
                    return False

            # Sessions on the same day can't overlap, and need a little gap between them.
            if other_day == day:
                other_end = other_start + other_goal.duration
                if start < other_end + rules.buffer and other_start < end + rules.buffer:
                    return False
        return True

    def search() -> bool:
        nonlocal steps
        steps += 1
        if steps > max_steps:
            return False
        if len(assignment) == len(variables):
            return True

        # Pick the unfilled session with the fewest workable slots left.
        best_var, best_options = None, None
        for var, (goal, _) in enumerate(variables):
            if var in assignment:
                continue
            options = [slot for slot in domains[var] if fits(var, *slot)]
            if not options:
                return False  # Someone has nowhere to go, so this path is a dead end.
            if best_options is None or len(options) < len(best_options):
                best_var, best_options = var, options

        # Try the nicest slots first, according to the scoring in suggest.py.
        goal = variables[best_var][0]
        best_options.sort(key=lambda slot: slot_score(goal, slot, load))

        for day, start in best_options:
            assignment[best_var] = (day, start)
            load[day] = load.get(day, 0) + 1
            if search():
                return True
            del assignment[best_var]
            load[day] -= 1
        return False

    if not search():
        return None

    sessions = []
    for var, (day, start) in assignment.items():
        goal = variables[var][0]
        sessions.append(Session(goal.name, day, start, start + goal.duration))
    return sorted(sessions, key=lambda s: (s.day, s.start))
