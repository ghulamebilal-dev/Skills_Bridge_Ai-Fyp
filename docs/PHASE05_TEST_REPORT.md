# Phase 05 Test Report — Gamification & Student Engagement

Date: 2026-12-22 (PKT). Environment: build VM, SQLite, Firefox
(Playwright). Docker/PostgreSQL/Redis and live SMTP were **not run**
(no Docker in VM) — first `docker compose up` + `alembic upgrade head`
on the owner's machine is still pending and must not be called verified
until then.

## Backend

Command: `cd backend && python -m pytest -q` (fresh venv,
`requirements-dev.txt`).

Result: **187 passed** (161 pre-existing Phase 01–04 + 26 new Phase 05),
1 pre-existing Starlette deprecation warning.

New tests (`backend/tests/test_phase05_gamification.py`) cover:

- XP awarding at configured values per event type; admin config change
  affects future awards only; no manual XP endpoint (POST → 404).
- Duplicate idempotency (sequential duplicate + direct unique-constraint
  violation; savepoint pattern). Threaded race tests are flaky on SQLite
  and were not used — the DB unique key is the enforcement.
- Farming prevention: milestone toggle cannot re-award; Phase 03
  assessment XP capped at 3 awards/local day.
- Ledger reconciliation: cached total equals `xp_events` sum.
- Level progression (620 XP = Level 5 Rising Expert), level-up recorded
  once, admin threshold change validated strictly increasing.
- Badge unlocking per category, no duplicates, locked progress.
- Challenge creation (admin), progress from real activity records,
  completion + idempotent reward, expiry with no reward.
- Streaks: consecutive days, missed day covered by banked freeze,
  timezone boundary (Asia/Karachi local date), login-only day not
  counted, backfill from history.
- Leaderboard: ranking, weekly/monthly windows, subject, peers, privacy
  opt-out (not listed, private self-rank), alias display, pagination,
  rank change.
- Rewards: unlock, equip frame/title, certificate download owner-only.
- Notifications: dedupe keys, per-category preferences, XP threshold.
- Admin: CRUD for XP config/levels/badges/challenges/rewards, audit log
  entries, non-admin blocked (403).
- Security: student-only endpoints, cross-student access impossible (no
  `student_id` params honored), client XP manipulation rejected.
- Migration `d5e6f7a8b9c0`: upgrade from Phase 04 head `c9d0e1f2a3b4`
  with legacy rows → downgrade → re-upgrade.

One pre-existing test expectation was updated with a comment:
`test_phase2_regressions.py` assessment XP delta 50 → 70, because the
first meaningful activity of the day now also earns the Phase 05
daily-goal 20 XP. All other pre-existing tests pass unmodified.

## Frontend

- `npm run typecheck` clean; `npm run lint` 0 errors (2 pre-existing
  `no-img-element` warnings in phase03.tsx); `npm run build` passes with
  all new routes.
- Live smoke `frontend/scripts/phase05-smoke.mjs` against seeded backend
  (fresh SQLite, dev tokens) + production frontend: **28/28 passed**.
  Journey student (onboarding + preferences + 100% assessment + path
  milestone = 230 XP, Level 2, 5/22 badges) → gamification dashboard
  sections/toggles, study session start/end, badges + filter, challenges
  daily/weekly, leaderboard opt-in save + visibility, subject tab,
  rewards, XP history, levels, legacy redirects, student dashboard
  summary, admin login → creates challenge → student sees it, mobile
  420px no horizontal overflow. One real bug found and fixed during
  smoke (mobile grid min-content overflow), then rebuilt and re-ran green.
- Screenshots: `docs/screenshots/phase05/` (01 gamification dashboard,
  02 badges, 03 challenges, 04 leaderboard, 05 rewards, 06 XP history,
  07 admin gamification, 08 student dashboard, 09 mobile). Dashboard and
  mobile visually inspected against the reference (navy/cyan, level
  shield, hexagon badges, streak/challenge/leaderboard cards).

## Honest gaps

- Equip/certificate buttons are implemented and API-tested, but the
  smoke student (Level 2) had no unlocked reward, so the browser smoke
  verified locked hints rather than an actual equip/download click.
- Certificate is Markdown, not PDF (brief allowed either).
- Smoke used Firefox; a quick Chrome check on the owner's machine is
  worthwhile. Live SMTP/payments/LLM remain untested (dev-token /
  sandbox / fallback defaults).
