# Phase 04 Test Report — Hybrid AI Recommendation Engine & Learning Path

Date: 2026-12-22. Environment: SQLite + Firefox (Playwright) in the build
VM. Docker/PostgreSQL/Redis, live SMTP/payments/LLM and a live semantic
embedding provider were **not run**; first `docker compose up` +
`alembic upgrade head` still needed on Ameer's machine.

## Backend — pytest

```
cd backend && python -m pytest -q
161 passed, 1 warning (pre-existing Starlette deprecation)
```

145 Phase 01–03 tests + 16 new Phase 04 tests
(`tests/test_phase04_recommendations.py`) covering:

- Student learning profile build, completeness, refresh/version bump after
  preference change.
- Content-based ranking: relevant item outranks irrelevant fixture.
- Eligibility: unverified teacher/mentor excluded server-side; detail 404
  for ineligible items.
- Rules: over-budget downranking and hard exclusion above cap × multiplier;
  FREE-budget gate.
- Collaborative filtering with constructed real signals from other student
  accounts; sparse/cold-start fallback (CF weight scales to 0, redistributed
  to content).
- Hybrid weights normalized (sum ≈ 1), breakdown present, match score
  0–100, explanations non-empty and grounded in components.
- Teacher/course/mentor/resource lists + filters (subject, price,
  experience, rating, availability, mode, level, free/paid, search).
- Feedback: NOT_INTERESTED suppresses, LIKE boosts, saved list, request
  alternatives differs from previous top items, regenerate rate limit 429.
- Learning path: AI-Engineer goal order/prerequisites, skip-proficient with
  reason, weak-area remediation inserted, duration math
  (ceil(remaining/weekly_hours)), milestone PATCH progress, Markdown
  download content, regenerate archives previous version.
- Mentor express-interest creates mentorship request, duplicate pending
  returns existing.
- Security: teacher role 403 on Phase 04 APIs, cross-student milestone 404.
- Migration `c9d0e1f2a3b4`: upgrade from Phase 03 head `b8c9d0e1f2a3` with
  legacy rows → downgrade → re-upgrade.
- Performance: overview generation on seeded data ~37 ms (asserted
  < 2,000 ms in test; first cold call incl. startup ~506 ms in smoke).

## Frontend

```
npm run typecheck   # exit 0
npm run lint        # exit 0, 0 errors, 2 pre-existing <img> warnings in phase03.tsx
npm run build       # exit 0, all 8 Phase 04 routes in route table
```

## Browser smoke — Playwright/Firefox, seeded SQLite + production frontend

```
SB_DB_PATH=/tmp/sb04.db node frontend/scripts/phase04-smoke.mjs
Phase04 smoke: 23/23 passed
```

Journey: fresh student completes Phase 03 onboarding/preferences/adaptive
assessment via API → recommendations overview (cards + methodology label) →
teachers filter + save + compare modal → courses → recommendation detail
(why + score breakdown) → mentors + express interest → resources (sample
catalog label) → learning path generate (skip-proficient + remediation
visible) → Download Plan file → not-interested feedback → saved page →
dashboard recommendations/learning-path sections → cold-start fresh student
(missing-steps CTA) → mobile no horizontal overflow → landing + admin login
regressions. Screenshots in `docs/screenshots/phase04/` (10 images), visually
compared against the Phase 04 reference and iterated (card title width,
hourly-price "Free" mislabel fixed, priority rendering crash fixed,
generate/PATCH response shape aligned to contract).

## Evaluation (simulated)

Offline fixture evaluation: averages P@5 0.68, P@10 0.46, Recall@10 0.87,
NDCG@10 0.845, coverage@10 0.875, mean diversity@10 0.892 — **simulated on
synthetic fixtures, not real students**. See
`RECOMMENDATION_EVALUATION.md`.

## Unrun / unverified (plainly)

- Docker/PostgreSQL/Redis not run (no Docker in VM); tested on SQLite.
- Live semantic embeddings (sentence-transformers/OpenAI-compatible) not
  run; default hashing embeddings are a lexical approximation, labelled.
- Real-user recommendation evaluation not possible yet (no production
  interaction history); CF is unit-tested with constructed signals only.
- Live SMTP/payments/LLM not tested (dev-token/sandbox/fallback defaults).
- Smoke used Firefox; a quick Chrome check is worthwhile.
