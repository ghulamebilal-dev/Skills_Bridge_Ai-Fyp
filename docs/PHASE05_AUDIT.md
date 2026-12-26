# Phase 05 Audit — Gamification & Student Engagement

Phase 05 extends the Phase 04 codebase
(`skillbridge-ai-phase04-recommendations`, pytest 161, migration head
`c9d0e1f2a3b4`) in a fresh copy, `skillbridge-ai-phase05-gamification`.
Phase 01–04 code and ZIPs are untouched. Phase 6 was not started; no
virtual classroom, live video, real-time messaging, complete course
delivery, mental-health screening, psychologist consultation or wellbeing
analytics logic was added.

## What already existed (inherited blueprint gamification)

- `backend/app/core/phase2.py`: `XP_RULES`, `award_xp()` with unique
  idempotency keys and savepoint-based duplicate handling, badge/challenge
  checks, `level_for_xp()` formula, `current_streak()` from
  `LearningActivityEvent`.
- `backend/app/db/models_phase2.py`: `XpEvent` (append-only ledger),
  `Badge`, `StudentBadge`, `GamificationGoal`, `Challenge`,
  `ChallengeCompletion`.
- Award call sites already wired to real events: lesson completion,
  course enrolment/completion, legacy assessment submit/pass bonus,
  booking/trial completion, goal completion, mentorship sessions.
- Legacy student pages `/gamification` and `/rewards` on the old
  `/gamification/me` API.

## Reused / consolidated (one source of truth)

- **`XpEvent` remains the single XP ledger.** No parallel balance was
  created; the new cached account total is reconciled to the ledger sum
  on every access. Legacy `award_xp()` now reads admin-configured XP
  values, records meaningful daily activity, and delegates post-award
  evaluation (badges, challenges, streaks, levels, rewards,
  notifications) to the Phase 05 services lazily (no circular imports).
- Legacy badge codes (`streak_3`, `streak_7`, etc.) and legacy one-off
  challenges keep working and cannot double-pay: challenge completion
  XP reuses the legacy idempotency key.
- Existing notification system, audit log, RBAC, rate limiter, RoleShell
  and Phase 03/04 student data (assessment attempts, category results,
  learning-path milestones, preferences) are reused.
- Legacy `/gamification` and `/rewards` pages now redirect to
  `/student/achievements` and `/student/rewards`. The legacy
  `level_for_xp` formula and legacy gamification endpoints are unchanged
  for backward compatibility; the new named levels live in their own
  table and the frontend uses `/phase05/*`.

## Built in Phase 05

- Backend: `app/db/models_phase05.py`, modular `app/modules/phase05/`
  (catalog, xp, levels, badges, challenges, streaks, leaderboard,
  rewards, study_sessions, notifications, router), migration
  `d5e6f7a8b9c0` (extends `xp_events`, `badges`, `challenges`; 11 new
  tables), event hooks in Phase 03 (onboarding, preferences, assessment)
  and Phase 04 (milestone completion), admin gamification APIs.
- Frontend: gamification dashboard at `/student/achievements`, badges,
  challenges, leaderboard, rewards, XP history, levels pages, student
  dashboard summary section, admin `/admin/gamification`, sidebar items
  Challenges / Leaderboard / Rewards.
- Rules are documented in `docs/GAMIFICATION_RULES.md`; verification in
  `docs/PHASE05_TEST_REPORT.md`.

## Honest limitations

- Community Contributor badge is seeded **inactive**: there is no real
  community feature in the app yet, so it cannot be earned honestly.
- Certificates download as Markdown (the brief allowed PDF/Markdown;
  reportlab is not in requirements).
- Concurrency idempotency is enforced by the DB unique constraint +
  savepoint pattern and tested via duplicate + constraint violation;
  threaded race tests on SQLite would be flaky.
- Docker/PostgreSQL/Redis and live SMTP were not run in the build VM
  (SQLite + Firefox smoke); first `docker compose up` + migration on the
  owner's machine is still pending.
