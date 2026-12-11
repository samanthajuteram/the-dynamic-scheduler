# Figures out when I'm free. This is where each goal's "domain" comes from:
# the list of every (day, start time) that a session could possibly use.

from scheduler.models import Constraints, Goal


def free_gaps(busy: list[tuple[int, int]], rules: Constraints) -> list[tuple[int, int]]:
    """Given the busy blocks on one day, return the open stretches of time between them."""
    gaps = []
    cursor = rules.day_start

    for start, end in sorted(busy):
        # Leave a little breathing room on both sides of anything that's already booked.
        start -= rules.buffer
        end += rules.buffer
        if start > cursor:
            gaps.append((cursor, min(start, rules.day_end)))
        cursor = max(cursor, end)

    if cursor < rules.day_end:
        gaps.append((cursor, rules.day_end))

    return [(start, end) for start, end in gaps if end > start]


def candidate_slots(goal: Goal, days, busy_by_day: dict, rules: Constraints) -> list[tuple[int, int]]:
    """List every (day, start) where a full session of this goal fits in my free time."""
    slots = []
    for day in days:
        for gap_start, gap_end in free_gaps(busy_by_day.get(day, []), rules):
            # Start at whichever is later, the gap or the goal's earliest time,
            # then round up so sessions begin on tidy times like :00 or :30.
            start = max(gap_start, goal.earliest)
            start = -(-start // rules.step) * rules.step
            finish_by = min(gap_end, goal.latest)

            while start + goal.duration <= finish_by:
                slots.append((day, start))
                start += rules.step
    return slots
