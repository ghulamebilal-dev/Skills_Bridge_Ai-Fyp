# SkillBridge AI — FINAL Complete Package (Phases 01–07)

This package contains the complete code of every phase of the exact-UI SkillBridge AI build.

## Which folder should you run?

**Run `Phase07_AI_Assistant/`** — it is the final integrated system. Each phase extended the previous one, so Phase 07 already contains all Phase 01–06 functionality plus the AI Teaching Assistant. The Phase01–Phase06 folders are the preserved snapshots exactly as delivered at each step, kept for reference/history.

## Contents

| Folder | What it is | Backend tests at delivery | Files |
|---|---|---|---|
| Phase01_Exact_UI | Exact UI, auth, role dashboards foundation | 119 passed | 294 |
| Phase02_Dashboards | Role dashboards and profile management | 133 passed | 327 |
| Phase03_Student_Journey | Onboarding and adaptive assessment (provisional IRT) | 145 passed | 350 |
| Phase04_Recommendations | Hybrid recommendations and learning paths | 161 passed | 388 |
| Phase05_Gamification | Gamification and student engagement | 187 passed | 425 |
| Phase06_LMS | Virtual classroom scheduling and LMS | 214 passed | 483 |
| Phase07_AI_Assistant | AI Teaching Assistant and RAG learning support | 236 passed | 513 |

## Setup (final system)

1. Open `Phase07_AI_Assistant/` and read its `README.md`.
2. Copy `.env.example` files to `.env` and fill your own values (database, secrets, optional LLM/payment/SMTP keys). No real secrets are included in this package.
3. `docker compose up --build`, then run database migrations (`alembic upgrade head`) as described in the README.
4. Seed/demo accounts are documented in the README; demo data is labelled demo in the UI.

## Honest status notes

- Tested on SQLite + Firefox Playwright smoke; Docker/PostgreSQL/Redis were not run on the build machine — first `docker compose up` on your machine is still required.
- Live video: scheduling + teacher-supplied meeting link (enrolled-only) works; no meeting-provider API credentials are configured.
- Payments are sandbox/test mode only until you add live keys.
- AI assistant runs in clearly-labelled course-grounded RAG mode until you add LLM/embedding keys in `.env` (see `docs/AI_ARCHITECTURE.md` in Phase07).
- Adaptive assessment IRT parameters are provisional, not calibrated.

Phase 8 has not been started.
