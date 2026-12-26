# Gamification rules

Transparent, server-enforced, and designed to encourage learning without
punishing breaks.

## XP earning rules

| Action | XP | Idempotency key |
|---|---|---|
| Complete a lesson | 20 | `lesson:{student}:{lesson}` |
| Enroll in a course | 10 | `enroll:{enrollment}` |
| Complete a course | 100 | `course-complete:{enrollment}` |
| Submit an assessment | 30 | `attempt:{attempt}` |
| Score 80%+ on an assessment | +20 | `attempt-bonus:{attempt}` |
| Complete a booking | 25 | `booking-complete:{booking}` |
| Complete a free trial | 15 | `trial-complete:{trial}` |
| Complete a learning goal | 40 | `goal:{goal}` |
| Complete a mentorship session | 25 | `mentorship-session:{session}` |
| Complete a challenge | challenge reward | `challenge:{challenge}:{student}` |

Every award is an append-only row in `xp_events` with a **unique
idempotency key**, so retries, double-clicks and replayed requests can never
pay out twice (verified by tests). There is no endpoint that lets a user set
or edit their own XP.

## Levels

Level *n* starts at `100 × (n−1)²` XP (L1 = 0, L2 = 100, L3 = 400, L4 = 900…).

## Streaks

Consecutive UTC days with learning activity. Missing days pause/reset the
count — XP and badges are **never removed**.

## Badges

First Steps (first lesson), Course Finisher, Assessment Ace (80%+),
3-Day / 7-Day Streak, 500 XP Club, Goal Setter, Research Explorer.
Each badge can be earned once (`uq_student_badge`).

## Daily / weekly goals

Student-set XP targets (defaults 50/day, 250/week). Progress counts XP events
in the current UTC day / ISO week.

## Challenges

Seeded catalog: Lesson Sprint (5 lessons → 50 XP), Quiz Trio (3 assessments
→ 60 XP), Session Starter (2 completed bookings → 50 XP). Admins can
activate/deactivate challenges.

## Leaderboard privacy

**Opt-in only.** Students appear only if they enabled `leaderboard_opt_in`,
and calm-mode students never appear. No wellbeing data is involved at any
point; gamification receives at most the student's own calm-mode flag.
