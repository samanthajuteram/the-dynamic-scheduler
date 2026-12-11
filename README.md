# the-dynamic-scheduler

If you are anything like me, goal setting and scheduling is the way you run your life. For me, I set fitness, reading, and study goals weekly. On many occasions, something comes up or simple fatigue has me missing the allotted time I set out for these goals, leaving me with the "I missed it, so the week is ruined" feeling.

This idea came to me in my Introduction to Artificial Intelligence class at UCI. We were covering Constraint Satisfaction Problems and how they can be used to find solutions when there are multiple variables, constraints, and possible outcomes. It got me thinking: what if I could apply this concept to my own weekly schedule?

Instead of treating a missed task as a failed goal, what if my schedule could adapt around it?

The goal of this project is to build a scheduling system that takes my weekly goals, available time, and personal constraints into account, then creates a schedule that can adjust when life gets in the way. If I miss a workout, fall behind on reading, or have an unexpected commitment, the scheduler should be able to reconsider the remaining week and find a feasible way to fit things back in.

The big idea is that **A schedule should work around your life, not the other way around**

## Setup

You'll need Python 3.10 or newer.

```
pip install -r requirements.txt
```

## Running the app

```
streamlit run app.py
```

The app opens in your browser. Your goals, commitments, and schedule are saved in a `scheduler.db` file in the project folder, so they're still there next time.

## How to use it

1. **Add your commitments.** In the Commitments tab, enter anything that can't move, like classes or work shifts. You can pick several days at once.
2. **Add your goals.** In the Goals tab, say how many times a week you want to do each one, how long each session is, and when in the day it can happen. The importance slider decides what gets dropped first if the week gets too full.
3. **Plan your week.** In the This week tab, click **Plan a fresh week**.
4. **Check things off.** As the week goes on, mark sessions as done in the table at the bottom and click **Save changes**.
   You can also change a session's day or time there. Moved sessions are kept in place when you replan; untick **Keep time** to let the scheduler move them again.
5. **When life happens, replan.** Missed a workout or got a surprise commitment? Add any new commitment, make sure the sidebar shows the right day and time, then click **Life happened, replan from now**. Finished and kept sessions stay put, and everything else gets fit into the rest of the week.

You can adjust the general rules in the sidebar, like the earliest and latest times anything can be scheduled, the most goal sessions allowed in one day, and the break between back-to-back things.

## Architecture overview

```
app.py                     Streamlit interface: tabs, forms, calendar, buttons
scheduler/
  models.py                The data: goals, commitments, sessions, and rules
  availability.py          Finds free time and lists every slot a session could use
  csp.py                   The constraint satisfaction solver
  suggest.py               Slot preferences, plus planning, replanning, and trimming
  storage.py               Saves and loads everything with SQLite (scheduler.db)
tests/test_scheduler.py    Tests for the solver and replanning
```

```mermaid
flowchart TD

subgraph group_interface["Streamlit interface"]
  node_streamlit_app["Streamlit app tabs<br/>[app.py]"]
end

subgraph group_planning_engine["Planning engine"]
  node_planner["Planning replanning scoring<br/>[suggest.py]"]
  node_csp_solver["CSP backtracking solver<br/>[csp.py]"]
  node_availability["Free-time availability<br/>[availability.py]"]
end

subgraph group_persistence["Persistence"]
  node_data_models["Data models<br/>[models.py]"]
  node_storage["SQLite storage<br/>[storage.py]"]
  node_sqlite_db[("scheduler.db database")]
end

node_user(("User"))

node_user -->|"adds goals commitments"| node_streamlit_app
node_streamlit_app -->|"loads saves data"| node_storage
node_streamlit_app -->|"calls plan replan"| node_planner
node_streamlit_app -->|"creates domain records"| node_data_models
node_storage -->|"reads writes"| node_sqlite_db
node_storage -->|"maps model dataclasses"| node_data_models
node_planner -->|"delegates to solve"| node_csp_solver
node_planner -->|"uses domain types"| node_data_models
node_csp_solver -->|"requests candidate slots"| node_availability
node_csp_solver -->|"scores slots via"| node_planner
node_availability -->|"uses goal rules"| node_data_models

click node_streamlit_app "https://github.com/samanthajuteram/the-dynamic-scheduler/blob/main/app.py"
click node_data_models "https://github.com/samanthajuteram/the-dynamic-scheduler/blob/main/scheduler/models.py"
click node_planner "https://github.com/samanthajuteram/the-dynamic-scheduler/blob/main/scheduler/suggest.py"
click node_csp_solver "https://github.com/samanthajuteram/the-dynamic-scheduler/blob/main/scheduler/csp.py"
click node_availability "https://github.com/samanthajuteram/the-dynamic-scheduler/blob/main/scheduler/availability.py"
click node_storage "https://github.com/samanthajuteram/the-dynamic-scheduler/blob/main/scheduler/storage.py"

classDef toneNeutral fill:#f8fafc,stroke:#334155,stroke-width:1.5px,color:#0f172a
classDef toneBlue fill:#dbeafe,stroke:#2563eb,stroke-width:1.5px,color:#172554
classDef toneAmber fill:#fef3c7,stroke:#d97706,stroke-width:1.5px,color:#78350f
classDef toneMint fill:#dcfce7,stroke:#16a34a,stroke-width:1.5px,color:#14532d
classDef toneRose fill:#ffe4e6,stroke:#e11d48,stroke-width:1.5px,color:#881337
classDef toneIndigo fill:#e0e7ff,stroke:#4f46e5,stroke-width:1.5px,color:#312e81
classDef toneTeal fill:#ccfbf1,stroke:#0f766e,stroke-width:1.5px,color:#134e4a
class node_streamlit_app,node_user toneBlue
class node_planner,node_csp_solver,node_availability toneAmber
class node_data_models,node_storage,node_sqlite_db toneMint
```

Every file shares the data classes in `models.py`, so it's left out of the diagram to keep it readable.

When you click **Plan a fresh week** or **Life happened, replan from now**:

1. `app.py` loads your goals, commitments, sessions, and rules from `storage.py`.
2. It hands them to `plan_week` or `replan_week` in `suggest.py`.
3. `suggest.py` works out how many sessions each goal still needs and what time is off limits, then asks `csp.py` to solve it.
4. `csp.py` uses `availability.py` to find each session's possible slots, then searches for a schedule that follows every rule.
5. The result goes back through `suggest.py`, gets saved by `storage.py`, and is shown in the app.

Times are stored as minutes after midnight (9:30 AM is 570), and days as numbers from 0 (Monday) to 6 (Sunday). Plain numbers keep the scheduling math simple.

## Methodology

### Scheduling as a constraint satisfaction problem

A constraint satisfaction problem (CSP) has three parts: variables that need values, a domain of possible values for each variable, and constraints that limit which combinations are allowed. Here's how a week maps onto that:

- **Variables:** every session that needs a time. If I want to work out 3 times and read 4 times, that's 7 variables: Workout #1 to #3 and Reading #1 to #4.
- **Domains:** every (day, start time) where a session fits. A slot only counts if it lands in my free time, stays inside the goal's time window (like "no workouts before 6 AM"), and leaves a short break around commitments.
- **Constraints:**
  - Sessions can't overlap, and need a short break between them.
  - A goal gets at most one session per day.
  - No day can have more than the daily session limit.

### Searching for a schedule

The solver uses backtracking search. It gives one session a time, checks that nothing is broken, and moves to the next. If it gets stuck, it backs up and tries a different time. A few classic techniques keep it fast:

- **Minimum remaining values:** it always fills the session with the fewest options left first, because that's the one most likely to cause trouble later.
- **Forward checking:** after each choice, it checks whether any remaining session has run out of options. If one has, it backs up right away instead of continuing down a dead end.
- **Breaking symmetry:** Workout #1 on Monday and #2 on Wednesday is the same schedule as #1 on Wednesday and #2 on Monday. To avoid trying both, a goal's sessions are kept in day order. Each session's domain is also trimmed so it leaves enough days before and after it for the goal's other sessions.
- **Quick checks up front:** if a goal wants more sessions than it has free days, or the week asks for more sessions than the daily limits allow, the solver says no right away without searching.

### Choosing good slots, not just allowed ones

The rules decide what's allowed, but some allowed schedules are nicer than others. When picking a slot, the solver tries lighter days first, so sessions spread across the week instead of piling up, and then earlier times within the goal's window. This is a value ordering heuristic: it doesn't change what's allowed, only which choices get tried first.

### When the week can't fit everything

Sometimes there truly isn't enough time. Instead of failing, the scheduler drops one session from the least important goal, using the importance slider, and tries again. It repeats until a schedule works, then tells you what had to be dropped. This way a busy week still keeps the goals that matter most.

### Replanning when life happens

Replanning solves a smaller version of the same problem, for the rest of the week only:

- Finished sessions and sessions marked **Keep time** stay where they are. They count toward each goal's weekly total, and their time is off limits.
- Unfinished sessions that are already over are marked as missed.
- The part of today that has already passed is off limits.
- Each goal then gets as many new sessions as it still needs, placed from now until Sunday.

So a missed workout doesn't ruin the week. It just gets moved into the time that's left.

## Running the tests

```
pytest
```
