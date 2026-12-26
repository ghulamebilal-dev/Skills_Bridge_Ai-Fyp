# Phase 03 Test Report

Environment: build VM, SQLite substitute database (no Docker/PostgreSQL/
Redis available), Firefox via Playwright. Docker/PostgreSQL/Redis, live
SMTP, live payments/LLM and live IRT calibration were NOT run — see
"Unrun" below. Nothing below claims otherwise.

## Backend

Command: `python -m pytest -q` (backend/)
Result: **145 passed** (133 Phase 01/02 + 12 new Phase 03), 1 warning
(Starlette TestClient deprecation, pre-existing).

New Phase 03 tests (`backend/tests/test_phase03_student_journey.py`):
onboarding draft/complete/validation/profile-sync, preferences full flow +
validation, engine estimation monotonicity + SE shrinkage + thresholds,
bank size/coverage + answer-leak assertions, simulated all-correct /
all-wrong / alternating patterns through the real API, resume interrupted
attempt, duplicate-submit idempotency, early-submit and non-current-answer
guards, cross-student 404, other-role 403, journey aggregate, and Alembic
migration upgrade from Phase 02 head (`a7b8c9d0e1f2`) with a legacy user
row -> head (`b8c9d0e1f2a3`) -> downgrade -> re-upgrade.

## Simulated student patterns (engine, prior theta 0)

| Pattern | Items | Score | Theta | SE | Level | Difficulty path |
|---|---|---|---|---|---|---|
| All correct | 20 (max) | 100% | 3.13 | 0.42 | Advanced | MMHHHHHHHHHHHHHHHHHH |
| All wrong | 20 (max) | 0% | -3.12 | 0.43 | Beginner | MEEEEEEEEEEEEEEEEEEE |
| Alternating | 15 (SE stop) | 53.3% | 0.20 | 0.35 | Intermediate | MMMMMMMMMMMMMMM |
| Mostly correct (3/4) | 16 (SE stop) | 75% | 1.97 | 0.36 | Advanced | MMHHHHHHHHHHHHHH |

Theta trajectories (after each answer):
- All correct: 0.64, 0.98, 1.38, 1.66, 1.97, 2.20, 2.38, 2.51, 2.63,
  2.68, 2.75, 2.82, 2.89, 2.95, 3.01, 3.03, 3.06, 3.08, 3.11, 3.13
- All wrong: -0.44, -0.97, -1.29, -1.51, -1.74, -1.92, -2.06, -2.18,
  -2.28, -2.40, -2.52, -2.62, -2.71, -2.79, -2.87, -2.93, -2.99, -3.04,
  -3.09, -3.12
- Alternating: 0.64, 0.17, 0.52, 0.23, 0.47, 0.24, 0.37, 0.19, 0.31,
  0.16, 0.26, 0.14, 0.23, 0.13, 0.20

All patterns covered all 10 categories with no repeated items. Extreme
patterns run to the 20-item maximum because SE stays above the 0.38 target
beyond the bank's difficulty range (documented in
ADAPTIVE_ASSESSMENT_MODEL.md); mixed patterns stop early at 15-16 items.

## Frontend

- `npm run typecheck`: clean.
- `npm run lint`: 0 errors, 2 warnings (pre-existing `<img>` LCP warnings
  for the hero illustration, same pattern as Phase 02).
- `npm run build`: production build clean, including new routes
  `/student/onboarding`, `/student/assessment`,
  `/student/assessment/results`, `/student/preferences`.

## Browser smoke (Playwright/Firefox, seeded SQLite + prod frontend)

Command: `SB_DB_PATH=/tmp/sb03.db node frontend/scripts/phase03-smoke.mjs`
Result: **18/18 passed** — register, verify (dev token), first login
routes to onboarding, onboarding 4 steps, complete -> assessment, adaptive
answering through the UI (16 questions, mostly-correct pattern; correct
answers read from the seed DB by the harness only), submit confirmation
modal, results score/level/strengths, preferences 6 steps + confirmation,
dashboard onboarding/score/goal/skill overview, reload persistence, mobile
assessment without horizontal overflow, landing + admin-login regressions.
Screenshots in `docs/screenshots/phase03/` (onboarding academic/technical,
assessment question, results, preferences goals, updated dashboard, mobile
assessment), visually compared against the reference image.

## Unrun / unverified (plainly)

- Docker / PostgreSQL / Redis: not run (no Docker in VM); tested on
  SQLite. First `docker compose up` + `alembic upgrade head` still needed
  on the owner's machine.
- Live SMTP: not tested; dev-token flow used with EXPOSE_DEV_TOKENS=true.
- Live payments / LLM: not tested (sandbox/fallback defaults, unchanged).
- IRT calibration: not performed; parameters are provisional by design.
- Chromium: smoke used Firefox; a quick Chrome check is worthwhile.
