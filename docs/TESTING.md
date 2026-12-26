# Testing guide

## Backend (pytest)

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```

Covers: registration/login/refresh-rotation/logout, public-admin rejection,
role-change impossibility, email verification + password reset, RBAC,
suspension, marketplace search/filters/sort, unverified-teacher invisibility,
favourites, the 3-trial cap + duplicate guard, rejected/cancelled allowance
release, teacher/student schedule conflicts, availability enforcement,
booking state machine + review rules, teacher verification + credential
privacy + listing moderation flow, upload validation, admin stats/reports/
audit, contact/notifications, health/AI status, and Alembic upgrade/downgrade.

Tests run against a temporary SQLite database with the real seed data so they
work anywhere; the schema uses portable types and a partial unique index that
exists on both SQLite and PostgreSQL. **For full fidelity, also run them
against PostgreSQL** by setting `DATABASE_URL` to a disposable Postgres
database before invoking pytest (the app itself always uses PostgreSQL in
Docker). Note the test fixture drops/creates tables — never point it at a
database you care about.

## Frontend

```bash
cd frontend
npm ci
npm run typecheck
npm run lint
npm run build
```

## End-to-end (Playwright)

Requires the stack running (Docker or local backend+frontend on :8000/:3000)
with seed data:

```bash
cd frontend
npx playwright install firefox   # or chromium
npm run test:e2e -- --project=firefox
```

Covers home search → marketplace, seeded teacher listing + level filter,
demo student login → dashboard with trial usage, all public pages, student
registration → dashboard, teacher + admin dashboards (admin credentials via
`E2E_ADMIN_EMAIL` / `E2E_ADMIN_PASSWORD`, defaulting to the seeded
`admin@skillbridge.example` / `AdminPass123` used in local test runs),
marketplace compare + min-budget filter + teacher detail, and contact-form
submission with a console-error check.

## End-to-end workflow pass (2026-12-12)

A 213-check live workflow script was run against uvicorn + a fresh
Alembic-migrated, seeded database (SQLite substitute — Docker/PostgreSQL/
Redis/Python 3.14 remain unrun in that VM): auth lifecycle, RBAC, teacher
profile/listings/credentials/availability, admin verification/moderation/
suspension/audit, every marketplace filter + sort + pagination, favourites,
trial cap/conflicts/state machine, bookings/reviews, notifications, CORS.
Result after fixes: 213/213 passed, no 500s. Bugs found and fixed are covered
by `backend/tests/test_regressions.py`.

## Phase 2 test record (2026-12-12, this build VM)

Environment limits, stated plainly: **no Docker, no PostgreSQL, no Redis,
Python 3.12 only** in the build VM (Docker image targets Python 3.14,
PostgreSQL 18 + pgvector, Redis 8). Backend tests ran on temporary SQLite;
the live stack ran as uvicorn + production Next.js build. Docker Compose,
PostgreSQL/pgvector behaviour, Redis, Python 3.14 runtime and Chromium E2E
remain **unrun** until executed on a Docker machine.

Actually run:
- Backend pytest: **42 passed** (27 Phase 1 + 15 Phase 2: courses/enrollment/
  access/progress, assessment validation/scoring/late submission, adaptive
  baseline, gamification + duplicate-XP prevention + leaderboard privacy,
  mentorship, wellbeing consent/privacy/safety-guidance, appointment/notes
  privacy, classroom authorization + WebSocket signaling auth, sandbox
  payment/refund, teacher dashboard, announcements, AI honesty).
- Migration: Phase 1 schema with legacy rows → `alembic upgrade head`
  (Phase 2) → seed (idempotent, run twice) → downgrade to Phase 1 head →
  re-upgrade. 68 tables total.
- Live API workflow script against uvicorn: **25/25 checks passed**, zero
  500s in the backend log.
- Frontend: `tsc --noEmit` clean, ESLint clean (0 errors/warnings),
  `next build` success (24 routes).
- Playwright (Firefox): **14/14 passed** (8 Phase 1 + 6 Phase 2: course
  enrollment/progress, assessment attempt/scoring, gamification/research/
  wellbeing pages, psychologist dashboard, teacher Phase 2 overview,
  classroom page).

## Phase 1+2 end-to-end system audit (2026-12-12)

Deep live audit against uvicorn (fresh Alembic-migrated + seeded SQLite
substitute) and a production Next.js build. Docker/PostgreSQL/Redis/
Python 3.14/Chromium/two-browser WebRTC media remain unrun in this VM.

- Live API journeys: **366/366 checks passed, zero 500s** — Phase 1
  regression (auth/refresh/reset/verify/role-escalation, verification
  lifecycle, marketplace filters/sorts/favourites, trial cap/conflicts,
  booking lifecycle, admin audit, credential privacy), course journey
  (moderation gate, material gating, progress %, XP-once), assessments
  (answer hiding, duplicate/foreign/invalid/incomplete/late rejection,
  max attempts, adaptive baseline), gamification (idempotency, self-award
  probes, leaderboard opt-in/calm-mode), learning paths, research
  mentorship/projects/documents, wellbeing (PHQ-9/GAD-7 every score band,
  Q9 safety guidance, consent grant/revoke, teacher/admin/other-psych
  denial, notes privacy), classroom (authorization, attendance, WS
  signaling auth incl. ended-session rejection), sandbox payments
  (double-pay, refunds, IDOR, card-data probe incl. DB scan), notifications/
  announcements, security probes (IDOR sweep, validation fuzz, rate-limit
  429, suspension blocking).
- Backend pytest: **52 passed** (42 prior + 10 audit regressions in
  `backend/tests/test_phase2_regressions.py`).
- Playwright Firefox: **18/18 passed** (14 prior + 4 audit specs in
  `frontend/e2e/audit.spec.ts`: screening UI flow, all routes 200, mobile
  viewport, console-error sweep).
- Frontend `tsc` + ESLint clean, `next build` 24 routes, `npm ci` clean
  from lockfile (375 packages), compose YAML x3 validated.
- Migrations: empty -> Phase 1 head (legacy row inserted) -> head (68
  tables, row preserved) -> downgrade -1 -> re-upgrade -> downgrade base
  -> re-upgrade. Seed run twice idempotent.

Bugs found and fixed in this audit (regression-tested): sandbox double-pay
via two pending checkouts and course re-pay; checkout of cancelled/rejected
bookings and unapproved/non-course listings; partial-refund re-checkout;
refund over-refund race + DB check constraint (migration
`c7e2a91f4b60`); classroom arbitrary-participant injection into booking
sessions, student standalone-session spam, past sessions, WS signaling
bypassing suspension/session-end, WS hub crashes/DM broadcast fallback,
attendance self-certification outside the scheduled window; wellbeing
consent for nonexistent/unverified psychologists, unverified psychologist
screening access, consultation notes on pending appointments, psychologist
profile null-update 500, appointment confirm/complete time guards, audit-log
wellbeing metadata; junk Authorization header falling back to cookie auth
(rate-limit bucket minting) + rate-limiter keying/eviction; notification
unread count capped at page size; stale in-progress assessment attempt
blocking retries forever; mentorship student self-completion XP farm;
leaderboard filtering after LIMIT; preferences null/invalid-slot 500s;
goal-completion XP daily cap; admin sandbox volume/recipient counts.
- Concurrency probes (live, 8-way lesson-complete + 6-way refund):
  all lesson completions 200 with XP awarded exactly once; exactly one
  refund succeeded, rest 409, refunded == amount. This exposed SQLite
  savepoint/locking 500s, fixed via savepoint-scoped XP/badge/challenge/
  progress inserts and the SQLAlchemy pysqlite BEGIN IMMEDIATE + WAL
  recipe in `app/db/session.py` (PostgreSQL unaffected).
- Second code-audit round (learning/research/dashboards, read-only agents):
  fixed paid-course paywall bypass (enrollment now PENDING_PAYMENT until
  sandbox checkout succeeds; full refund revokes access), assessment
  pre-reading (questions only inside a started attempt), answer-key leak
  across retakes (revealed only when attempts exhausted), per-attempt XP
  farming (XP once per assessment, none for empty submits), unverified
  teacher assessment publishing, published-question edits, approved-course
  content swaps without re-review (edits return course to PENDING_REVIEW;
  enrolled students keep access), public moderation_note leak, knowledge
  gaps cross-contaminating subjects, mentorship future-session completion
  XP farm (mentor-only + session must have started + mentorship confirmed
  + upcoming-session cap + participant-only scheduling), goal null-PATCH
  500, preferences merged budget/slot validation, unbounded input caps,
  video_url scheme allowlist, >255-char upload filenames, strict level
  gate (unset level is not eligible). Regression tests added.
- Final numbers after audit round 2: live API journeys **370/370**,
  pytest **56 passed**, Playwright Firefox **18/18**, tsc/ESLint clean,
  production build 24 routes.

## Phase 3 test record (2026-12-12, this build VM)

Same environment limits as Phase 2: **no Docker, no PostgreSQL, no Redis,
Python 3.12 only** in the build VM. Backend tests ran on temporary SQLite;
Docker Compose, PostgreSQL/pgvector DDL (including the Phase 3
`embedding_vector` column + HNSW index), Redis, Python 3.14 runtime and
Chromium E2E remain **unrun** until executed on a Docker machine. No LLM
credentials were available, so the live-provider path is covered by a mocked
provider test only; optional extras in `backend/requirements-ai.txt`
(LangGraph/scikit-learn/SentenceTransformers) are not installed and their
adapters are tested for honest unavailable behaviour, not real inference.

Verified by the coordinator on the integrated tree (live uvicorn +
production Next.js build, fresh Alembic-migrated seeded SQLite):

- Backend pytest: **76 total, including 20 new Phase 3 tests**
  (`backend/tests/test_phase3_ai.py` 11 + `test_phase3_ml.py` 9): honest
  status contract, assistant fallback intents in English/Urdu, write-action
  and prompt-injection blocking, assistant roles + conversation ownership,
  tool permissions, RAG upload/search permissions + injection document,
  baseline recommendations + eligibility, adaptive session flow with no
  answer-key leak, prediction `NOT_TRAINED` + wellbeing boundary, teacher
  draft/insights, explain-concept without answer keys, linear regression
  against known values, metrics/evaluation helpers, IRT
  probability/information/theta recovery, calibration utility ordering,
  deterministic hashing embeddings, admin dataset validation + synthetic
  guard, registry lifecycle on a real-format dataset through
  deploy-then-archive, admin model creation + evaluations, mocked
  OpenAI-compatible LLM provider.
- Frontend: `tsc --noEmit` clean, ESLint clean, `next build` success
  (**27 routes** reported; includes `/assistant`, `/adaptive`, `/admin/ai`).
- Playwright: `frontend/e2e/phase3.spec.ts` exists (6 specs: assistant
  honest provider status + fallback answer, suggested prompt + sample
  document, student dashboard baseline recommendations + honest performance
  card, adaptive page session start, teacher AI drafting/insights, admin AI
  registry/dataset warnings). **Full suite run: Playwright Firefox
  24/24 passed** (Phase 1+2+3 specs), zero backend 500s. Chromium not
  installed in the build VM, not run.

### Phase 3 deep E2E audit (12 Dec 2026, after Phase 3 delivery)

Live uvicorn (fresh Alembic-migrated + seeded SQLite substitute) +
production Next.js build + two read-only code audits (assistant/tools
security; RAG/recommendations/IRT/ML/registry/docs). A 122-check live
probe covered assistant intents EN/Urdu/Roman-Urdu, tool own-data/no-write
rules, prompt injection (direct + uploaded document), RAG
upload/search/citations/permissions, recommendations, adaptive sessions,
ML dataset/registry lifecycle, monitoring/eval metrics and the wellbeing
boundary: **122/122 passed after fixes, zero backend 500s**.

Issues found and fixed (regression tests in
`backend/tests/test_phase3_zz_audit_regressions.py`, 11 tests): adaptive
sessions could oracle graded answer keys (now practice-bank only via
`assessments.is_practice`, migration `d4e5f6a7b8c9`); irrelevant hashing
matches became citations (relevance floor + distinctive-term citation
filter + match-centred snippets); upload extension/content-type must
agree and binary text is rejected; CSV NaN/Inf/out-of-range rows are
dropped; registry TRAINED/EVALUATED/APPROVED cannot be faked manually and
artifact/dataset checksums are verified before deploy/predict/train;
retired/unavailable model labels are honest; wellbeing queries route to
support guidance; intent ties resolve to the specific phrase; teacher
recommendations require an approved listing; suspended teachers' courses
no longer surface via assistant search; monitoring input summaries are
shape-only; LLM path delimits untrusted content, blocks flagged
injections and validates output claims/citations; AI endpoints are
rate-limited with a per-user document quota; `/ai/status` + `/ai/models`
require authentication; frontend dead delete buttons / false indexed
message / duplicate form labels fixed.

Final results: backend pytest **87 passed** (76 + 11 audit regressions),
Playwright Firefox **24/24** across the full suite (one duplicate-label
flake fixed at source), `tsc`/ESLint clean, `next build` 27 routes,
Alembic Phase-2-head → head → downgrade → re-upgrade OK, seed idempotent.
Still unrun in this VM: Docker Compose, PostgreSQL/pgvector, Redis,
Python 3.14, Chromium, two-browser WebRTC media, live LLM provider.
