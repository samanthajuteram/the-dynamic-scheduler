# The Streamlit app. Run it with:  streamlit run app.py
#
# There are three tabs: the weekly schedule, my goals, and my fixed commitments.
# The sidebar holds the general rules and what day and time it is right now.

import datetime as dt

import pandas as pd
import streamlit as st

from scheduler import storage
from scheduler.models import DAYS, Constraints, FixedEvent, Goal, to_clock
from scheduler.suggest import plan_week, replan_week

st.set_page_config(page_title="The Dynamic Scheduler", layout="wide")


def to_minutes(t: dt.time) -> int:
    return t.hour * 60 + t.minute


def to_time(minutes: int) -> dt.time:
    return dt.time(minutes // 60, minutes % 60)


db = storage.connect()
rules = storage.load_rules(db)
goals = storage.load_goals(db)
fixed = storage.load_fixed(db)
sessions = storage.load_sessions(db)

st.title("The Dynamic Scheduler")
st.caption("A schedule should work around your life, not the other way around.")


# Sidebar: the rules for the week, and what "now" is

with st.sidebar:
    st.header("Right now")
    today = st.selectbox("Today is", range(7), index=dt.date.today().weekday(), format_func=DAYS.__getitem__)
    now = to_minutes(st.time_input("Current time", dt.datetime.now().time().replace(second=0, microsecond=0),
                                   key="now"))

    st.header("Rules")
    with st.form("rules"):
        day_start = st.time_input("Earliest anything can start", to_time(rules.day_start))
        day_end = st.time_input("Latest anything can end", to_time(rules.day_end))
        max_per_day = st.number_input("Most goal sessions in one day", 1, 10, rules.max_sessions_per_day)
        buffer = st.number_input("Break between things (minutes)", 0, 120, rules.buffer, step=5)
        step = st.selectbox("Sessions start on the", [15, 30, 60], index=[15, 30, 60].index(rules.step),
                            format_func=lambda m: f"{m} minute mark")
        if st.form_submit_button("Save rules"):
            storage.save_rules(db, Constraints(to_minutes(day_start), to_minutes(day_end),
                                               step, max_per_day, buffer))
            st.rerun()


schedule_tab, goals_tab, fixed_tab = st.tabs([" This week", " Goals", " Commitments"])


# Schedule tab

with schedule_tab:
    plan_col, replan_col = st.columns(2)
    if plan_col.button("Plan a fresh week", type="primary", width="stretch",
                       help="Start over and schedule every goal from Monday."):
        sessions, notes = plan_week(goals, fixed, rules)
        storage.save_sessions(db, sessions)
        st.session_state.notes = notes or ["Everything fit. Have a great week!"]
    if replan_col.button("Life happened, replan from now", width="stretch",
                         help="Keep what's done or marked 'Keep time', and fit everything else into the rest of the week."):
        sessions, notes = replan_week(goals, fixed, sessions, rules, today, now)
        storage.save_sessions(db, sessions)
        st.session_state.notes = notes or ["The rest of the week is all set."]

    for note in st.session_state.get("notes", []):
        st.info(note)

    if not goals:
        st.write("Add some goals in the **Goals** tab to get started.")

    # Progress toward each goal this week.
    if goals:
        st.subheader("Progress")
        cols = st.columns(len(goals))
        for col, goal in zip(cols, goals):
            done = sum(1 for s in sessions if s.goal_name == goal.name and s.status == "done")
            col.metric(goal.name, f"{done} / {goal.sessions_per_week}")
            col.progress(min(done / goal.sessions_per_week, 1.0))

    # The week at a glance: one column per day, with commitments and goal sessions together.
    st.subheader("The week")
    icons = {"planned": "🟦", "done": "✅", "missed": "❌"}
    day_cols = st.columns(7)
    for day, col in enumerate(day_cols):
        col.markdown(f"**{DAYS[day][:3]}**" + (" ⬅️" if day == today else ""))
        items = [(e.start, f" {to_clock(e.start)} – {to_clock(e.end)}  \n{e.name}")
                 for e in fixed if e.day == day]
        items += [(s.start, f"{icons[s.status]} {to_clock(s.start)} – {to_clock(s.end)}  \n{s.goal_name}"
                            + (" *(kept)*" if s.keep else ""))
                  for s in sessions if s.day == day]
        for _, text in sorted(items):
            col.markdown(text)

    # Checking things off, or moving a session to a different time.
    if sessions:
        st.subheader("Check things off or move things around")
        st.caption("Click a day or time to change it, then save. Moved sessions are kept automatically, "
                   "so replanning works around them. Untick \"Keep time\" to let replanning move it again.")
        table = pd.DataFrame([{
            "Goal": s.goal_name, "Day": DAYS[s.day],
            "Start": to_time(s.start), "End": to_time(s.end), "Status": s.status, "Keep": s.keep,
        } for s in sessions])
        edited = st.data_editor(
            table, hide_index=True, width="stretch", disabled=["Goal"],
            column_config={
                "Day": st.column_config.SelectboxColumn(options=DAYS, required=True),
                "Start": st.column_config.TimeColumn(format="h:mm a", step=60 * 15, required=True),
                "End": st.column_config.TimeColumn(format="h:mm a", step=60 * 15, required=True),
                "Status": st.column_config.SelectboxColumn(options=["planned", "done", "missed"], required=True),
                "Keep": st.column_config.CheckboxColumn("Keep time", help="Replanning won't move this session."),
            },
        )
        if st.button("Save changes"):
            if (edited["End"] <= edited["Start"]).any():
                st.error("Every session needs to end after it starts.")
            else:
                for session, row, old in zip(sessions, edited.itertuples(), table.itertuples()):
                    session.day = DAYS.index(row.Day)
                    session.start = to_minutes(row.Start)
                    session.end = to_minutes(row.End)
                    session.status = row.Status
                    # If the session was moved, keep it there unless the box was unticked just now.
                    moved = (row.Day, row.Start, row.End) != (old.Day, old.Start, old.End)
                    session.keep = bool(row.Keep) or (moved and old.Keep == row.Keep)
                storage.save_sessions(db, sessions)
                st.rerun()


# Goals tab

with goals_tab:
    st.subheader("Add or update a goal")
    st.caption("Using a name that already exists will update that goal.")
    with st.form("goal", clear_on_submit=True):
        name = st.text_input("Goal", placeholder="Workout, Reading, Study...")
        a, b, c = st.columns(3)
        per_week = a.number_input("Times per week", 1, 7, 3)
        duration = b.number_input("Minutes each time", 15, 480, 60, step=15)
        priority = c.slider("How important?", 1, 5, 3, help="When the week gets too full, lower ones get trimmed first.")
        d, e = st.columns(2)
        earliest = d.time_input("No earlier than", dt.time(6, 0))
        latest = e.time_input("Done by", dt.time(22, 0))
        if st.form_submit_button("Save goal"):
            if not name.strip():
                st.error("Give the goal a name.")
            elif to_minutes(latest) - to_minutes(earliest) < duration:
                st.error("That time window is too short for a session this long.")
            else:
                storage.save_goal(db, Goal(name.strip(), per_week, duration,
                                           to_minutes(earliest), to_minutes(latest), priority))
                st.rerun()

    for goal in goals:
        left, right = st.columns([5, 1])
        left.write(f"**{goal.name}**: {goal.sessions_per_week}× a week, {goal.duration} min, "
                   f"between {to_clock(goal.earliest)} and {to_clock(goal.latest)}, importance {goal.priority}")
        if right.button("Remove", key=f"goal-{goal.id}"):
            storage.delete_goal(db, goal.id)
            st.rerun()


# Commitments tab

with fixed_tab:
    st.subheader("Add a commitment")
    st.caption("Things that can't move. Add surprises here too, then replan.")
    with st.form("fixed", clear_on_submit=True):
        name = st.text_input("What is it?", placeholder="Class, work shift, dinner...")
        days = st.multiselect("Which days?", range(7), format_func=DAYS.__getitem__)
        a, b = st.columns(2)
        start = a.time_input("Starts", dt.time(9, 0))
        end = b.time_input("Ends", dt.time(10, 0))
        if st.form_submit_button("Save commitment"):
            if not name.strip() or not days:
                st.error("Give it a name and pick at least one day.")
            elif end <= start:
                st.error("It needs to end after it starts.")
            else:
                for day in days:
                    storage.save_fixed(db, FixedEvent(name.strip(), day, to_minutes(start), to_minutes(end)))
                st.rerun()

    # The list of commitments can be edited right in the table. To remove one,
    # select its row by clicking on the left edge, then click the trash can.
    if fixed:
        st.subheader("Your commitments")
        st.caption("Click a name, day, or time to change it. To remove one, select its row and click the trash can.")
        table = pd.DataFrame([{
            "Name": e.name, "Day": DAYS[e.day], "Start": to_time(e.start), "End": to_time(e.end),
        } for e in fixed])
        edited = st.data_editor(
            table, hide_index=True, width="stretch", num_rows="dynamic",
            column_config={
                "Day": st.column_config.SelectboxColumn(options=DAYS, required=True),
                "Start": st.column_config.TimeColumn(format="h:mm a", step=60 * 15, required=True),
                "End": st.column_config.TimeColumn(format="h:mm a", step=60 * 15, required=True),
            },
        )
        if st.button("Save commitments"):
            # Ignore any half-filled rows that were added in the table.
            rows = edited.dropna()
            if (rows["End"] <= rows["Start"]).any():
                st.error("Every commitment needs to end after it starts.")
            else:
                storage.replace_fixed(db, [
                    FixedEvent(row.Name, DAYS.index(row.Day), to_minutes(row.Start), to_minutes(row.End))
                    for row in rows.itertuples()
                ])
                st.rerun()
