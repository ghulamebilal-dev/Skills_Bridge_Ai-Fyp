# SkillBridge AI Blueprint v2 — Gap Audit

Snapshot: 2026-12-15 ~18:42 UTC (23:42 PKT), repo `~/workspace/skillbridge-ai-v2`
(copy of the tested previous build plus in-flight v2 additions landing the same
minute: `backend/app/modules/blueprint_api/`, `backend/app/modules/ai/blueprint.py`,
`backend/app/db/models_v2.py`, payment providers, blueprint frontend routes).
Blueprint source: `skillbridge-ai-v2-build/blueprint-v2.txt` (3509 lines, Sections
0–13 + Appendices A–E). Method: grep/read of frontend routes
(`frontend/src/app/**/page.tsx`, 87 pages), backend routers
(`backend/app/modules/**/router.py`, wired in `backend/app/main.py` under
`/api/v1`), models (`backend/app/db/models*.py`), migrations, config, and tests
(`backend/tests/`, `frontend/e2e/`). No code was run for this audit; "present"
means code exists and is wired, not that it was executed in this audit.

## Status definitions

- **Present** — canonical route/path (or exact equivalent) with substantive logic.
- **Partial** — equivalent under a different path, a thin wrapper/re-export, a
  canonical path with incomplete behaviour, or logic present but not wired/evaluated.
- **Missing** — no route, screen, or equivalent found by grep.

## Summary counts (207 rows)

| Group | Present | Partial | Missing | Total |
|---|---|---|---|---|
| SCR-* screens (§4.3) | 8 | 38 | 1 | 47 |
| API-* endpoints (§7, incl. WS, 090a, 053*, internal I) | 21 | 60 | 9 | 90 |
| FR-01..30 (Appendix A) | 1 | 28 | 1 | 30 |
| AI-01..09 (§8) | 1 | 8 | 0 | 9 |
| R-01..17 (§2) | 1 | 15 | 1 | 17 |
| DEC-01..14 (§1.6) | 4 | 9 | 1 | 14 |
| **Total** | **36** | **158** | **13** | **207** |

Headline: the previous build already covered most behaviour under legacy
routes/paths; the v2 additions add canonical aliases, events/certificates/
guardian/crisis models, pure-function AI-01..09 (`ai/blueprint.py`), and real
payment providers. The dominant gap class is **partial**: thin 2-line frontend
re-exports and 37-line list pages, canonical API aliases with hardcoded/thin
payloads, no 2FA, no mentor role, no encrypted `mental_health` storage, and
untrained/un-evaluated ML (honestly labelled `NOT_TRAINED`/baseline).

## Version deviations — NOTE ASSUMPTION

Blueprint §5.3/DEC-09 specifies Next.js 14, Node 20, Python 3.11,
PostgreSQL 15, Redis 7. The repo instead uses, and this audit records as
**NOTE ASSUMPTION** (keep the tested stack; do not downgrade):

| Layer | Blueprint | Repo evidence |
|---|---|---|
| Next.js / React | 14 / (React 18 era) | `next 16.5.1`, `react 19.3.1` (`frontend/package.json`) |
| Node | 20 | `node:24-alpine` (`frontend/Dockerfile`) |
| Python | 3.11 | `python:3.14-slim` image (`backend/Dockerfile`); code also runs on 3.12 in the build VM (`docs/TESTING.md`: tests on Python 3.12, Docker/PostgreSQL/Redis/Python 3.14 unrun there) |
| PostgreSQL + pgvector | 15 | `pgvector/pgvector:pg18` (`docker-compose.yml`) |
| Redis | 7 | `redis:8-alpine` (`docker-compose.yml`) |
| Tailwind | Tailwind CSS (config excerpt §3.2) | Tailwind 4.3.5, CSS-first `@theme` tokens (`frontend/src/app/globals.css`), no `tailwind.config.ts` |
| TypeScript / TanStack Query / RHF+Zod / lucide | specified | TS 5.9.3, `@tanstack/react-query` 5.108.7, `react-hook-form` 7.93 + `zod` 4.6.7 (used in login/contact only), `lucide-react` 1.91.0 |
| FastAPI / SQLAlchemy / Pydantic / Alembic | specified | FastAPI 0.168.0, SQLAlchemy 2.1.10, Pydantic 2.14.4, Alembic 1.20.1 (`backend/requirements.txt`) |
| ML libs | scikit-learn, NetworkX, Sentence Transformers, rank_bm25 | `networkx==3.4.2` + `scikit-learn==1.6.1` now in `requirements.txt`; sentence-transformers/langgraph only in optional `requirements-ai.txt` (not in base image); BM25 is hand-written (`ai/rag/pipeline.py`, `ai/blueprint.py`), no `rank_bm25` |
| Repo layout | `apps/web`, `services/api`, `ml/`, `infra/`, `scripts/seed_*.py` (§5.4) | `frontend/`, `backend/` (modules, not 7 services), no `ml/`/`infra/`/`scripts/`; seed is `backend/app/seed.py`; compose has db/redis/backend/frontend only — no coturn, LiveKit SFU, or MailHog service |
| PKs / enums | BIGSERIAL, PG enums, `vector(384)` | UUID string PKs, `native_enum=False` checked text (`db/models.py`, noted in `db/models_v2.py` docstring); pgvector column created by phase-3 migration but unmapped/unused per `docs/KNOWN_LIMITATIONS.md` |
| Access JWT | 15 min (§7.1) | `access_token_minutes: int = 30` (`backend/app/core/config.py`); refresh token returned in body + httpOnly cookie, also stored in localStorage per `docs/KNOWN_LIMITATIONS.md` |
| Passwords | Argon2id, min length 10 (§10.2) | Argon2id present (`core/security.py`); schema min length 8 (`backend/app/schemas.py`) |

## R-15 / DEC-08 deviation (user-ordered real payments)

Blueprint R-15/DEC-08: sandbox only, live keys rejected at startup. **The user
explicitly overrode this**: real payment gateway integration, live use with the
operator's own provider/merchant keys in `.env` (not provided). Repo state:
`backend/app/core/config.py` defaults to test/sandbox
(`payment_provider="sandbox"`, `payments_live_enabled=False`) and refuses
mismatched live/test Stripe keys, live mode without complete merchant keys, and
sandbox wallet URLs in live mode. Providers exist
(`payments/providers.py`, `stripe_provider.py`, `wallets.py` for
Easypaisa/JazzCash) with hosted checkout + signed webhooks in
`payments/router.py` (`/checkout/session`, `/webhook/stripe|easypaisa|jazzcash`,
`/refund`, `/earnings/mine`), alongside the legacy sandbox
`/checkout` + `/{id}/sandbox-pay`. No live keys are in the repo and no live
transaction has been exercised. This is a deliberate, documented deviation,
counted as Partial below, not a silent violation.

## Fake API / ML files to replace or remove

These still exist on disk but `fake_router` is **no longer wired** in
`backend/app/main.py` (replaced by `blueprint_router`), and config now defaults
`ml_model_provider="none"`:

- `backend/app/modules/ai/fake_api.py` — labelled placeholder API envelope.
- `backend/app/modules/ai/fake_ml_model.py` — `FakeMLModel` rules +
  `RealModelAdapter` (joblib artifact via `ML_MODEL_PROVIDER=real`,
  `ML_MODEL_PATH`); note its `get_model()` still returns the fake model if
  provider is set to `fake`.
- `backend/app/modules/ai/fake_router.py` — `/ai/fake/*` endpoints, unwired.
- `frontend/src/lib/fake-api.ts`, `frontend/src/components/fake-badge.tsx`.
- `backend/tests/test_fake_api_ml.py` (11 tests) — tests the placeholder layer.
- `docs/REPLACE_FAKE_API_AND_ML_MODEL.md` — replacement guide; update it when
  the files are deleted so it does not describe a bundled fake as current.
- Real replacements already present: LLM adapter (`ai/providers/llm.py`,
  OpenAI-compatible, env-configured, deterministic fallback), embeddings
  adapter (`ai/embeddings/providers.py`, hashing default / Sentence
  Transformers optional), payment providers (above), `ai/blueprint.py`
  pure-function AI modules. Still missing real artefacts: trained/evaluated
  AI-04/AI-05 models, calibrated IRT item bank, DEC-10 embedding model in the
  base image, live LLM/payment keys (operator-supplied).

## SCR-* screens (§4.3) — 8 present / 38 partial / 1 missing

Canonical blueprint routes mostly exist as 2-line re-exports of legacy pages
(e.g. `frontend/src/app/student/page.tsx` → `../dashboard/student/page`) or
37-line generic list pages calling one API; that is Partial unless the target
page substantively matches the screen spec.

| ID | Blueprint route | Status | Evidence / gap |
|---|---|---|---|
| SCR-P01 | `/` | Present | `app/page.tsx` (341 lines): hero, how-it-works, role cards, FAQ, real featured teachers via `/marketplace/teachers` |
| SCR-P02 | `/join` | Partial | `app/join/page.tsx`: 3 equal cards; no "mentors choose Teacher then Mentor" instruction found |
| SCR-P03 | `/signup/[role]` | Partial | No `app/signup/`; legacy `app/register/page.tsx` + `components/onboarding.tsx` (868 lines); academic level picked in onboarding, not at sign-up; onboarding pages link to nonexistent `/signup/student?resume=1` etc. |
| SCR-P04 | `/login`, `/login/2fa` | Partial | `app/login/page.tsx` (RHF+Zod); no `/login/2fa`, no 2FA anywhere |
| SCR-P05 | `/verify-email`, `/forgot-password`, `/reset-password` | Partial | Only `app/forgot-password/page.tsx`; verify/reset are token APIs (`auth/router.py`) with no landing pages |
| SCR-P06 | `/crisis` | Partial | No `app/crisis/`; crisis copy inline in `app/support/page.tsx` + `app/wellbeing/page.tsx`, contacts via API-078; not a static offline page, numbers [VERIFY] |
| SCR-P07 | `/certificates/verify/[code]` | Missing | No `app/certificates/`; only API-066 backend verify |
| SCR-S01 | `/student` | Present | Re-export of `app/dashboard/student/page.tsx` (484 lines) |
| SCR-S02 | `/student/onboarding/profile` | Partial | 25-line stepper shell linking to broken `/signup/...`; real form in `components/onboarding.tsx` |
| SCR-S03 | `/student/onboarding/preferences` | Partial | Same shell; budget/mode/availability in onboarding component, Research Mode choice not evidenced |
| SCR-S04 | `/student/onboarding/readiness` | Partial | Same shell; readiness copy present, consent-to-proceed not evidenced |
| SCR-S05 | `/student/assessment` | Partial | Re-export of `app/adaptive/page.tsx` (238 lines); no research block, save/exit partial |
| SCR-S06 | `/student/assessment/result` | Partial | Page exists but calls `GET /assessment/result`, which no backend router defines |
| SCR-S07 | `/student/assessments` | Partial | Re-export of `app/assessments/page.tsx`; attempt history via `/students/me/assessments`, trend not evidenced |
| SCR-S08 | `/student/recommendations` | Partial | Re-export of `app/marketplace/page.tsx` (teachers only); no Teachers/Courses/Events/Mentors tabs, match %/reason cards not on this page |
| SCR-S09 | `/student/teachers/[id]` | Present | Re-export of `app/teachers/[id]/page.tsx` (218 lines): bio, reviews, availability, trial/booking |
| SCR-S10 | `/student/wellbeing` | Partial | Re-export of `app/wellbeing/page.tsx` (205 lines): consent + one instrument at a time; guardian-consent UI and PHQ-9→GAD-7 sequence not evidenced |
| SCR-S11 | `/student/learning-path` | Partial | Re-export of `app/learning-path/page.tsx` (87 lines); pace/adaptation toggle not evidenced |
| SCR-S12 | `/student/courses`, `/[id]` | Present | Re-exports of `app/courses/page.tsx` + `[id]` (190 lines): catalog, lessons, enroll, complete |
| SCR-S13 | `/student/events`, `/[id]` | Partial | 37/46-line list/detail pages over API-060; register/pay/certificate actions not evidenced |
| SCR-S14 | `/student/classroom/[sessionId]` | Partial | Re-export of `app/classroom/[id]/page.tsx`: P2P audio/video/chat/leave; no screen share, whiteboard, files, recording |
| SCR-S15 | `/student/assistant` | Present | Re-export of `app/assistant/page.tsx` (419 lines): chat, citations, feedback, fallback states |
| SCR-S16 | `/student/research` | Partial | Re-export of `app/research/page.tsx`: mentors/projects/documents; no topics/papers/collab threads |
| SCR-S17 | `/student/progress` | Partial | Re-export of `app/progress/page.tsx` + legacy `/rewards`, `/gamification`; weekly quests/alias/calm switch not evidenced on-page |
| SCR-S18 | `/student/bookings` | Partial | 37-line generic list page; cancel/reschedule actions not evidenced |
| SCR-S19 | `/student/support` | Partial | Re-export of `app/support/page.tsx` (55 lines); psychologist slots/booking not on-page |
| SCR-S20 | `/student/settings` | Partial | Re-export of `app/settings/page.tsx` (52 lines); consent withdrawal, MH deletion, export, alias, calm controls not evidenced |
| SCR-E01 | `/expert` | Present | Re-export of `app/dashboard/teacher/page.tsx` (504 lines) |
| SCR-E02 | `/expert/onboarding` | Partial | 27-line shell linking to broken `/signup/teacher?resume=1`; real flow in onboarding component; mentor kind is a flag, not a role |
| SCR-E03 | `/expert/courses` | Partial | Re-export of student `app/courses/page.tsx`; course management lives in teacher dashboard/API, not this route |
| SCR-E04 | `/expert/events` | Partial | 37-line generic list page; create/publish/attendance/certificates UI not evidenced |
| SCR-E05 | `/expert/students` | Partial | 37-line generic list page calling a students endpoint; linked-only rule is backend-side per course |
| SCR-E06 | `/expert/materials` | Partial | 37-line generic list page; upload/ingestion UI is in assistant/admin AI pages, not here |
| SCR-E07 | `/expert/availability`, `/expert/bookings` | Partial | 37-line generic list pages; weekly-window API exists (`teachers/router.py`), slot accept/decline UI not evidenced |
| SCR-E08 | `/expert/classroom/[sessionId]` | Partial | Same classroom page as student; no host mute/record controls |
| SCR-E09 | `/expert/mentorship` | Partial | Re-export of `app/research/page.tsx`; mentor requests present, collab threads/topics absent |
| SCR-E10 | `/expert/analytics`, `/expert/earnings` | Partial | 37-line generic list pages; aggregates exist in teacher dashboard + payments earnings API |
| SCR-Y01 | `/psychologist` | Present | Re-export of `app/dashboard/psychologist/page.tsx` (285 lines) |
| SCR-Y02 | `/psychologist/onboarding` | Partial | 26-line shell linking to broken `/signup/psychologist?resume=1`; licence/profile API exists |
| SCR-Y03 | `/psychologist/appointments` | Partial | 37-line generic list page; confirm/decline/join/shared-context UI not evidenced |
| SCR-Y04 | `/psychologist/availability`, `/resources` | Partial | 37-line generic list pages; availability API exists, resources API (112) missing |
| SCR-A01 | `/admin` | Present | `app/admin/page.tsx` (438 lines) + `app/admin/ai/page.tsx` |
| SCR-A02 | `/admin/verification` | Partial | 37-line list page over API-121 (pending teachers only); full queue in `/admin#verification` |
| SCR-A03 | `/admin/users` | Partial | 37-line list page; suspend/restore in admin console, invite-admin absent |
| SCR-A04 | `/admin/content` | Partial | 37-line list page; listing moderation in admin console, crisis-contact management UI not evidenced |
| SCR-A05 | `/admin/reports`, `/admin/audit-logs` | Partial | 37-line list pages; reports are user reports, audit log API present |
| SCR-A06 | `/admin/settings` | Partial | 37-line list page; settings API PUT is non-persistent (env-managed) |

Navigation (§4.2): role nav configs exist in `frontend/src/components/role-shell.tsx`
(student/teacher/psychologist/admin; no mentor config), but several items point
at legacy routes (`/dashboard/student`, `/marketplace`, `/courses`) rather than
blueprint routes, and `components/chrome.tsx` links to `/student/assistant` /
`/student/assessment`. Design system (§3): tokens in `globals.css` match
§3.2 hex values, Inter/Nastaliq font stacks declared (font loading not
evidenced), `components/blueprint.tsx` adds CalmProvider/Banner, ConsentBlock,
CitationChip, MatchCard, Stepper, Skeleton, XPBar; `components/ui.tsx` holds
the older library. States/accessibility are per-page, not uniformly verified.

## API-* endpoints (§7) — 21 present / 60 partial / 9 missing

All paths below are under `/api/v1` (`backend/app/main.py`). Conventions (§7.1)
gaps applying across the table: error shape is FastAPI `{"detail": ...}`, not
`{error:{code,message,details}}`; pagination is ad hoc (`items` + page params
on some routes, no uniform `{items,page,page_size,total}`); rate limiting is an
in-process limiter (`core/phase2.py`), not Redis; no Idempotency-Key header
handling (idempotency is via DB keys/payload fields); OpenAPI is generated but
frontend types are hand-written (`frontend/src/lib/api.ts`), not generated.

| ID | Blueprint endpoint | Status | Evidence / gap |
|---|---|---|---|
| API-001 | POST `/auth/signup` | Partial | `POST /auth/register` (`auth/router.py`); admin→403 present; no mentor role, academic level not taken at sign-up |
| API-002 | POST `/auth/login` | Partial | Present; no `requires_2fa` branch; email-verified not gated at login |
| API-003 | POST `/auth/verify-email` | Present | `auth/router.py` token consume |
| API-004 | POST `/auth/2fa/verify` | Missing | No TOTP/OTP code anywhere (grep: only forgot-password matches) |
| API-005 | POST `/auth/refresh` | Present | Rotation + revocation of old refresh token; token also accepted in body |
| API-006 | POST `/auth/logout` | Present | Revokes refresh row, clears cookies; no Redis session |
| API-007 | POST `/auth/forgot-password` | Present | Uniform response, hashed action token |
| API-008 | POST `/auth/reset-password` | Present | Revokes all refresh tokens |
| API-009 | GET `/me` | Partial | `blueprint_api/router.py` `/me` (id/email/role/calm_mode); no onboarding state; richer legacy `GET /auth/me` |
| API-010 | GET `/students/me/overview` | Partial | Blueprint alias returns XP + top-3 recommendations only; richer `GET /students/me/dashboard` (`learning/router.py`) |
| API-011 | PUT `/students/me/profile` | Partial | `PUT /auth/me/student-profile` (level/institution/goals); no onboarding_step/save-resume state |
| API-012 | POST `/profile/intake` | Partial | `PUT /students/me/preferences` + goals endpoints; Research Mode/budget-period fields not evidenced |
| API-013 | PUT `/experts/me/profile` | Partial | `PUT /teachers/me` + `PUT /wellbeing/psychologists/me`; no unified expert profile, mentor is `is_research_mentor` flag |
| API-014 | POST `/consent` | Partial | `POST /wellbeing/consents`; types are screening/share_with_psychologist/consultation_notes/leaderboard, not screening/risk_model/data_sharing |
| API-015 | DELETE `/me` | Missing | No account-deletion route found |
| API-016 | POST `/consent/guardian/request` | Partial | `blueprint_api/router.py`: hashed token, 7-day expiry; guardian email not actually sent (no send call) |
| API-017 | POST `/consent/guardian/confirm` | Present | Public confirm, token cleared, expiry checked |
| API-020 | POST `/assessment/start` | Partial | `POST /ai/adaptive/sessions` + `POST /assessments/{id}/attempts`; no research block, item bank is teacher assessments |
| API-021 | GET `/assessment/next`, POST `/assessment/answer` | Partial | `POST /ai/adaptive/sessions/{id}/answer` returns next item; no GET next |
| API-022 | GET `/assessment/result` | Partial | Adaptive session detail + `GET /students/me/adaptive`; canonical path absent (frontend SCR-S06 calls it and will 404) |
| API-023 | GET `/assessment/history` | Partial | `GET /students/me/assessments` |
| API-030 | GET `/courses`, `/courses/{id}` | Present | `learning/router.py` catalog + detail |
| API-031 | POST/PUT `/courses` | Partial | No POST/PUT `/courses`; courses created as teacher services (`POST /teachers/me/services`), modules/lessons via learning router |
| API-032 | POST `/courses/{id}/publish` | Present | `learning/router.py` (+ unpublish) |
| API-033 | POST `/courses/{id}/enroll` | Present | Paid course locked until payment (regression-tested) |
| API-034 | POST `/courses/{id}/lessons/{lid}/complete` | Present | Emits XP via `award_xp` |
| API-035 | GET `/students/me/enrollments` | Partial | `GET /courses/mine` + dashboard; canonical path absent |
| API-036 | GET `/experts/me/students` | Partial | `GET /courses/{id}/students` (linked only); canonical path absent |
| API-040 | GET `/recommendations?type=…` | Partial | Blueprint alias: teacher/course only (event/mentor fall through to teachers), term scores hardcoded (content 0.6 etc.); real rankers at `/ai/recommendations/teachers|courses` |
| API-041 | POST `/recommendations/{id}/feedback` | Missing | No recommendation feedback/interactions route (assistant message feedback is different) |
| API-042 | GET `/learning-path` | Partial | Blueprint alias with hardcoded targets `["algorithms","web_development"]`; baseline path at `/students/me/learning-path` |
| API-043 | POST `/learning-path/regenerate` | Partial | Alias re-runs the same hardcoded path |
| API-044 | GET `/students/me/progress` | Partial | `GET /ai/performance/prediction` (NOT_TRAINED) + progress page; canonical path absent |
| API-050 | GET `/teachers`, `/teachers/{id}` | Partial | `GET /marketplace/teachers`, `/marketplace/teachers/{id}` (verified only) |
| API-051 | GET `/experts/{id}/slots`, PUT `/experts/me/slots` | Partial | Weekly availability windows (`/teachers/me/availability`, psychologist equivalent); no dated slots/`is_booked` model |
| API-052 | GET `/psychologists` | Partial | `GET /wellbeing/psychologists` |
| API-053 | POST `/bookings` | Partial | `POST /bookings` (class) + `POST /bookings/trials` (max 3 distinct teachers enforced) + `POST /wellbeing/appointments`; no unified kind/shared_context |
| API-054 | GET `/bookings` | Partial | `GET /bookings/mine` + `GET /wellbeing/appointments/mine` |
| API-055 | PATCH `/bookings/{id}` | Partial | `POST /bookings/{id}/decision`, trial/appointment decisions; confirm/decline/cancel present, reschedule absent |
| API-060 | GET/POST `/events` | Present | `blueprint_api/router.py` over `models_v2.Event`; create always draft, verified-host check on publish |
| API-061 | PUT `/events/{id}`, POST publish | Partial | Publish present; no PUT edit, no closed/live/completed/cancelled transitions |
| API-062 | POST `/events/{id}/register` | Present | Capacity + duplicate checks, unique constraint; paid events left `pending_payment` with no checkout link |
| API-063 | POST `/payments/checkout` | Present | Sandbox checkout + real-provider `POST /payments/checkout/session` (see R-15 deviation) |
| API-064 | POST `/events/{id}/attendance` | Partial | Manual student-id list by host, issues certificate code + XP; not classroom-presence/70% derived |
| API-065 | POST `/payments/webhook` | Partial | Split `/payments/webhook/stripe|easypaisa|jazzcash` with signature checks; canonical single path absent |
| API-066 | GET `/certificates/{code}/verify` | Present | Public verify returns holder/event/date/valid only |
| API-140 | GET `/gamification/profile` | Present | Blueprint alias (level/calm) + richer `GET /gamification/me` (streak/badges/challenges) |
| API-141 | GET `/quests` | Partial | Derived weekly quests from hardcoded path (`ai/blueprint.py:weekly_quests`); no persisted quests/user_quests |
| API-142 | GET `/leaderboard`, POST opt-in | Partial | `GET /gamification/leaderboard` (opt-in + calm filtered in SQL) + blueprint opt-in POST; no alias, weekly/level boards, or Redis sorted set |
| API-143 | PUT `/gamification/calm-mode` | Present | Blueprint alias persists `student_profiles.calm_mode` |
| API-I | `gamification.award(event)` internal | Partial | `core/phase2.py:award_xp` internal-only with idempotency key; XP values/level formula differ from §8.9, daily cap not enforced here |
| API-070 | GET `/screening/status` | Present | Consent/guardian/can_start; age known only if guardian row has DOB (see R-16) |
| API-071 | POST `/screening/submit` | Partial | Deterministic scorer + urgent crisis payload; `consent: bool = True` default in schema, answers stored plaintext in public schema, band returned to client |
| API-072 | GET `/screening/result` | Partial | Supportive message present, but raw `band` also returned |
| API-073 | DELETE `/me/mental-health-data` | Partial | Deletes `ScreeningResult` rows only; no checkins/risk/shared-context deletion, no audit row evidenced |
| API-074 | POST `/checkins` | Missing | No check-in route/model |
| API-075 | GET `/pace` | Partial | Returns calm_mode + normal/reduced; no adaptation preference state |
| API-076 | PUT `/pace/preference` | Missing | No pace-preference route (calm toggle API-143 is the nearest) |
| API-053* | POST `/bookings` kind=consultation | Partial | `POST /wellbeing/appointments`; student-chosen shared_context (nothing/band/note) not modelled |
| API-078 | GET `/crisis-contacts` | Present | DB contacts or env fallback, [VERIFY] note; fallback numbers are unverified placeholders in config default |
| API-080 | POST `/assistant/ask` | Partial | Blueprint alias retrieves only over client-supplied `chunks` (scope not enforced server-side); real assistant is `POST /ai/assistant/chat` with permission-filtered RAG |
| API-081 | POST `/assistant/feedback` | Partial | `POST /ai/assistant/messages/{id}/feedback` |
| API-082 | GET `/assistant/sources` | Partial | `GET /ai/documents` list; no source-collection abstraction |
| API-083 | GET `/assistant/history` | Partial | `GET /ai/assistant/conversations` + detail |
| API-084 | GET `/research/topics` | Missing | Research goals/projects exist; no topics endpoint |
| API-085 | POST `/documents`, GET status | Partial | `POST /ai/documents`, `GET /ai/documents/{id}`; ingestion synchronous, status on document |
| API-086 | GET `/research/papers` | Missing | No papers/abstracts endpoint or arXiv ingestion |
| API-087 | GET `/research/mentors`, POST `/mentor-requests` | Partial | `GET /research/mentors`, `POST /research/mentorships` |
| API-088 | GET/POST `/collab/threads` | Partial | Research projects/members/documents; no threads/messages model |
| API-090 | POST `/classroom/{session_id}/token` | Partial | `POST /classroom/sessions/{id}/join` returns ICE config; no short-lived join token, no 10-min window |
| API-WS | `/ws/classroom/{session_id}` | Partial | `WS /classroom/ws/{session_id}` with token + participant check; in-process signaling hub |
| API-090a | POST `/uploads` | Partial | `POST /teachers/me/credentials` (validated upload); no generic expert/psychologist upload endpoint |
| API-100 | GET `/experts/me/overview` | Partial | Blueprint alias returns event count only; richer `GET /teachers/me/dashboard` |
| API-101 | GET `/experts/me/students` | Partial | Same as API-036 |
| API-102 | GET `/experts/me/analytics` | Partial | Teacher dashboard aggregates; canonical path absent |
| API-103 | GET `/experts/me/earnings` | Partial | Blueprint alias scans all transactions and filters in Python; `GET /payments/earnings/mine` is the substantive route |
| API-110 | GET `/psychologists/me/overview` | Partial | Blueprint alias returns a note only; data via appointments/dashboard |
| API-111 | GET `/psychologists/me/appointments/{id}/context` | Partial | `GET /wellbeing/screening/students/{id}` gated by share consent; no per-appointment shared-context endpoint |
| API-112 | GET/PUT `/psychologists/me/resources` | Missing | No resources route/model |
| API-120 | GET `/admin/overview` | Partial | `GET /admin/stats`, `/admin/phase2-overview`, `/ai/admin/overview`; canonical path absent |
| API-121 | GET `/admin/verification` | Partial | Blueprint alias: pending teachers only (no mentors/psychologists/documents) |
| API-122 | POST `/admin/verify/{expert_id}` | Partial | `POST /admin/teachers/{id}/verification` + credential decisions; psychologist verification path not evidenced |
| API-123 | GET `/admin/users` | Present | Search/filter, operational metadata (`admin/router.py`) |
| API-124 | PATCH `/admin/users/{id}` | Partial | `POST /admin/users/{id}/status` suspend/restore |
| API-125 | POST `/admin/invitations` | Missing | Admin provisioning is env-seed only (`seed.py`, ADMIN_EMAIL/ADMIN_PASSWORD) |
| API-126 | GET/PATCH `/admin/content` | Partial | `GET /admin/listings` + listing decisions; no unified content moderation endpoint |
| API-127 | PUT `/admin/crisis-contacts` | Present | Replaces contact set (`blueprint_api/router.py`) |
| API-128 | GET `/admin/reports` | Partial | User-report queue, not aggregate reports; aggregates in phase2-overview |
| API-129 | GET `/admin/audit-logs` | Present | `admin/router.py` privileged action log |
| API-130 | GET/PUT `/admin/settings` | Partial | GET reports LLM/payments/registry; PUT echoes payload, persists nothing |

## FR-01..30 (Appendix A) — 1 present / 28 partial / 1 missing

| ID | Requirement | Status | Evidence / gap |
|---|---|---|---|
| FR-01 | Five academic levels | Partial | Levels seeded MATRIC..PHD (`seed.py`, `academic_levels`); `student_profiles.academic_level` free string, not on `users`, no student/level CHECK, mentor role absent |
| FR-02 | Adaptive skill assessment | Partial | IRT session flow (`ai/router.py`, `ai/services.py`, `ai/adaptive_learning/irt.py`); uncalibrated difficulty-mapped params, no 150-item bank/research block |
| FR-03 | Assessment results | Partial | Score/level/mastery in adaptive detail; SCR-S06 calls missing API-022 path |
| FR-04 | Consent and screening | Partial | Consent records + PHQ-9/GAD-7 (`wellbeing/router.py`, blueprint submit); consent types differ, submit consent defaults true |
| FR-05 | Deterministic scoring, supportive language | Partial | Two scorers: `ai/blueprint.py:score_screening` (§8.10 cut-offs) and wellbeing bands (minimal/mild/moderate ranges); non-diagnostic note present |
| FR-06 | Crisis guidance | Partial | Item-9 rule + safety payload + API-078; no `/crisis` page, contacts [VERIFY], config fallback unverified |
| FR-07 | Guardian consent for minors | Partial | `guardian_consents` model + API-016/017/070; DOB not collected in student profile, guardian email not sent, unknown age bypasses gate |
| FR-08 | Goal, budget, preferences | Partial | Preferences/goals endpoints + onboarding; budget min/max, no budget_period/Research Mode field evidenced |
| FR-09 | Teacher recommendation | Partial | Baseline weighted ranker with reasons (`ai/recommendations/engine.py`); no content embeddings/collaborative term in live path, match % only in blueprint alias with hardcoded terms |
| FR-10 | Course recommendation and path | Partial | Course ranker + baseline path; DAG path (`ai/blueprint.py:build_path`) not fed by real mastery |
| FR-11 | Workshop/seminar management | Partial | Events CRUD-lite (create/publish) + legacy teacher services; no edit/state machine/attendance-from-classroom |
| FR-12 | Workshop/seminar participation | Partial | Register + capacity checks; paid registration not linked to checkout, certificate only via manual attendance |
| FR-13 | Event recommendation | Missing | `type=event` not implemented (falls through to teachers); no event ranking |
| FR-14 | Virtual classroom | Partial | P2P WebRTC + WS signaling + chat; no screen share/whiteboard/files/recording/SFU/coturn service |
| FR-15 | Research Mode | Partial | Research page/projects/mentors; no research_mode flag, topics, papers, or level-adapted depth |
| FR-16 | Mentorship and collaboration | Partial | Mentorship requests/sessions/projects/documents; no collab threads/messages |
| FR-17 | AI study/research assistant | Partial | Permission-filtered hybrid RAG + citations + EN/UR fallback (`ai/rag/pipeline.py`, `ai/orchestration/graph.py`); hashing embeddings default, LLM unconfigured by default, blueprint `/assistant/ask` trusts client chunks |
| FR-18 | Stress risk classification | Partial | Consent-gated `stress_risk()` fusion shell (`ai/blueprint.py`) + `NOT_TRAINED` status (`ai/wellbeing/status.py`); no RF/LogReg model, features, or evaluation |
| FR-19 | Stress-aware adaptation | Partial | Calm flag → pace normal/reduced; no session-length/workload adaptation in path, no preference override (API-076) |
| FR-20 | Performance prediction | Partial | Features + Ridge training code + registry; prediction `NOT_TRAINED`/null until evaluated model deployed |
| FR-21 | Orchestration | Partial | Plain ordered `orchestrate()` (`ai/blueprint.py`) + assistant state machine; recommendation API does not call the orchestrator |
| FR-22 | Psychologist profiles and booking | Partial | Verified profiles, availability, appointments, share-consent screening view; shared_context choice/expiry absent |
| FR-23 | Credential verification and admin | Partial | Teacher verification queue/decisions, credential upload/download; psychologist/mentor verification and invite-admin incomplete |
| FR-24 | Payments, refunds, certificates | Partial | Sandbox + real-provider checkout/webhooks/refunds; certificate code + verify API, no PDF/QR generation, refund policy rules (24h/host-cancel) not evidenced |
| FR-25 | Consent withdrawal and deletion | Partial | Consent records can be re-recorded, MH deletion API-073; no account deletion, export, or settings UI evidenced |
| FR-26 | Free trial sessions | Present | Max 3 distinct teachers, one active trial per teacher, verified-only, DB partial unique index (`booking/router.py`, `models.py`); trials create no transaction |
| FR-27 | XP, levels, rewards | Partial | Ledger + levels + badges; XP amounts and level formula differ from §8.9, no daily cap in `award_xp` |
| FR-28 | Badges and quests | Partial | Badges + challenges (`core/phase2.py`); weekly path-based quests only as derived API-141 response |
| FR-29 | Streaks and opt-in leaderboard | Partial | Streak from activity days, opt-in leaderboard filtered in SQL; no freezes, alias, weekly/level board, or Redis set |
| FR-30 | Wellbeing-aware gamification | Partial | Calm mode hides leaderboard/streak in places + CalmBanner; quest lightening only in derived quests, streak still resets in `current_streak` |

## AI-01..09 (§8) — 1 present / 8 partial / 0 missing

Pure-function implementations for all nine now exist in
`backend/app/modules/ai/blueprint.py` (tested by
`backend/tests/test_blueprint_v2_ai_api.py`, 9 tests), alongside the older
service implementations. None has held-out evaluation metrics; registry seed
rows are placeholders (`docs/KNOWN_LIMITATIONS.md`), while
`ai/blueprint.py:MODEL_REGISTRY` labels AI-01/03/07/08/09 `integrated` with
`metrics: None` — that labelling itself risks R-11.

| ID | Module | Status | Evidence / gap |
|---|---|---|---|
| AI-01 | Adaptive assessment IRT 2PL | Partial | EAP estimate, max-information, stopping, score/level/mastery in both `ai/blueprint.py` and `ai/adaptive_learning/irt.py`; item params uncalibrated (a=1, b by tag), no item bank/Cronbach/discrimination report |
| AI-02 | Hybrid recommender | Partial | §8.3 weights/filters/explanation in `recommend()`; live ranker is baseline rules, content/collaborative/success terms not computed from real embeddings/interactions, no NDCG evaluation |
| AI-03 | Learning path DAG | Partial | Topological path with NetworkX-if-available (`build_path`), small built-in graph; not 40–60 seeded topics, not driven by real mastery/pace in API |
| AI-04 | Performance prediction | Partial | Ridge train/predict + NOT_TRAINED honesty; no OULAD/pilot training, CV MAE/RMSE vs baseline not reported |
| AI-05 | Stress risk RF vs LogReg | Partial | Consent gate + conservative fusion + calm flag; no trained model, features, independent label, or sensitivity/AUC |
| AI-06 | RAG assistant | Partial | BM25 + cosine + RRF k=60, cited-or-refuse, permission filtering, EN/UR; hashing embeddings default (DEC-10 model optional/uninstalled), in-memory retrieval, pgvector unused, no Recall@5/faithfulness evaluation |
| AI-07 | Orchestrator | Partial | Ordered plain-Python `orchestrate()` with guards; not wired into recommendations/path APIs, no persisted recommendation set |
| AI-08 | Gamification rules | Partial | §8.9 XP table/cap/levels/quests in `ai/blueprint.py`; live ledger uses different values/formula and no cap (see FR-27) |
| AI-09 | Screening scorer | Present | `score_screening()` matches §8.10 (totals, band cut-offs 10/15 [VERIFY], item-9 urgent, non-diagnostic message); integration caveats under API-071/R-04/R-06 |

## R-01..17 (§2 build contract) — 1 present / 15 partial / 1 missing

| ID | Rule | Status | Evidence / gap |
|---|---|---|---|
| R-01 | Backend authorization | Partial | `require_roles`/`get_current_user` dependencies + ownership checks in routers, RBAC tests (`test_auth.py`); not every route tested as every role, admin can observe classroom sessions |
| R-02 | No hard-coded dashboard numbers | Partial | Dashboards use API data with empty states; blueprint aliases hardcode recommendation terms/path targets, seed demo data exists |
| R-03 | No public admin registration | Present | Register rejects ADMIN with 403 (tested in `test_auth.py`, `test_blueprint_v2_ai_api.py`); admin via env seed; invitation API-125 missing |
| R-04 | Mental-health schema, encryption, restricted role | Missing | Migration `e5f6a7b8c9d0` creates empty `mental_health` schema + conditional grant on PostgreSQL only; screenings stored plaintext (`answers_json`) in public `screening_results`, no pgcrypto, no `MH_ENCRYPTION_KEY`, no grant test |
| R-05 | Deterministic crisis guidance first | Partial | Item-9 check in scorer before storage in blueprint submit, works without AI; consent defaults true, crisis contacts fallback unverified, no `/crisis` page |
| R-06 | Non-diagnostic wording | Partial | Non-diagnostic notes/messages present; band/score labels (`minimal/mild range`, raw `band`) still returned to clients |
| R-07 | XP exactly-once, internal only, daily cap | Partial | Internal `award_xp` + idempotency key + savepoint; no UNIQUE(user_id,event_ref) as specified (key is global), daily cap only on certificate path, XP values differ |
| R-08 | Only calm_mode crosses to gamification | Partial | Calm boolean on student profile, leaderboard/streak filtered by it; screening submit sets calm directly, no contract test on gamification input schema |
| R-09 | AI labelled, reasoned, fallback | Partial | Labels/reasons/fallbacks in assistant + recommendations; match % in blueprint alias is from hardcoded terms, not all AI surfaces show reasons |
| R-10 | RAG grounded + cited or refuse | Partial | Real assistant: permission-filtered retrieval, citations, refusal, injection-doc test; blueprint `/assistant/ask` accepts client-supplied chunks, deterministic fallback can answer non-document intents |
| R-11 | No AI claims without evaluated registry | Partial | NOT_TRAINED/baseline labelling is honest; `MODEL_REGISTRY` in `ai/blueprint.py` marks modules `integrated` with no metrics, landing page says "AI-powered" |
| R-12 | States, keyboard, responsive | Partial | Loading/empty/error components widely used, Playwright e2e exists; no axe/Vitest/RTL, no per-screen state checklist evidenced |
| R-13 | Alembic migrations reversible | Partial | 6 migrations incl. `e5f6a7b8c9d0_blueprint_v2` with downgrade (schema itself not dropped); no CI upgrade/downgrade evidence in repo |
| R-14 | Secrets server-side only | Partial | Env-based config, keys not returned by status endpoints; dev-token exposure flag, access token in localStorage, default JWT secret string in config |
| R-15 | Payments sandbox only | Partial | **User-ordered deviation** (see above): test/sandbox default, live only with explicit flag + operator keys, mismatch refusal; blueprint rule intentionally not followed |
| R-16 | Under-18 guardian consent gate | Partial | Gate exists when DOB is known via guardian row; DOB not collected at onboarding, unknown age can start screening |
| R-17 | Phase report + human approval | Partial | This audit is in `docs/reports/`; no PH-0..PH-9 reports or approval records found |

## DEC-01..14 (§1.6 locked decisions) — 4 present / 9 partial / 1 missing

| ID | Decision | Status | Evidence / gap |
|---|---|---|---|
| DEC-01 | Modular monolith | Present | One FastAPI app, module routers (`backend/app/modules/*`, `main.py`); module boundaries differ from §5.5 seven services |
| DEC-02 | One PostgreSQL + pgvector, mental_health schema | Partial | PG18 + pgvector image; schema created empty, screening data not in it, pgvector column unused |
| DEC-03 | Redis sessions/cache/rate limits/leaderboard | Partial | Redis provisioned + health-checked; sessions in DB, rate limiter and signaling in-process, leaderboard in SQL |
| DEC-04 | No agent framework, plain orchestrator | Partial | Plain workflow in `ai/blueprint.py` + assistant state machine; `langgraph` listed in optional `requirements-ai.txt` |
| DEC-05 | Classical interpretable ML only | Partial | Rules/IRT/Ridge code, scikit-learn in requirements; no trained models, hashing embeddings are not ML |
| DEC-06 | Deterministic screening/crisis | Present | Pure-code scorer + item-9 rule, no ML/LLM in path |
| DEC-07 | Admin by seed/invitation only | Present | Env-seeded admin, public admin sign-up rejected; invitation endpoint missing (API-125) |
| DEC-08 | Sandbox payments behind adapter | Partial | Adapter present (Stripe/Easypaisa/JazzCash) but live mode enabled by user override (R-15 deviation) |
| DEC-09 | Next.js 14 + TS + Tailwind + TanStack + RHF/Zod | Partial | Same stack family at newer versions (NOTE ASSUMPTION above); RHF/Zod used on few forms |
| DEC-10 | Multilingual Sentence Transformers, 384-dim | Partial | Dimension 384 configured; default embedder is hashing, ST adapter optional and not in base image |
| DEC-11 | LLM adapter, works disabled | Present | OpenAI-compatible adapter + labelled deterministic fallback; `llm_enabled` defaults true but blank provider falls back |
| DEC-12 | Gamification gets only calm_mode boolean | Partial | See R-08 |
| DEC-13 | One expert_profiles table by kind | Missing | Separate `teacher_profiles` / `psychologist_profiles`; mentor is a boolean flag, no `kind` |
| DEC-14 | English UI, EN/UR assistant, RTL Nastaliq | Partial | English UI, Urdu detection/answers, `--font-urdu` token; RTL rendering/font loading not evidenced |

## Cross-cutting gaps (§§3, 5, 6, 9–13)

- **Data model (§6):** UUID PKs instead of BIGSERIAL; missing/renamed tables
  include `expert_profiles`, `availability_slots`, `learning_paths`,
  `interactions`, `assessment_items`, `documents/document_chunks` (present as
  `ai_documents/ai_document_chunks`), `research_topics`, `collab_threads/messages`,
  `mental_health.*`, `gamification_profiles/xp_ledger/streaks/quests/user_quests`
  (present as `xp_events/challenges/challenge_completions`), `model_registry`
  (present as `model_metadata/model_versions`). Constraints present include
  trial partial-unique index, event-registration unique, payment amount/refund
  checks; missing include capacity CHECK, transactions idempotency unique as
  specified, HNSW/GIN indexes in use, consent index semantics.
- **Wellbeing/privacy (§9):** consent, share-gating, notes privacy, and
  teacher/admin exclusion are enforced in `wellbeing/router.py` with tests;
  encryption/schema separation (R-04), retention automation, shared-context
  expiry, guardian revocation UI, and verified crisis contacts [VERIFY] remain.
- **Security (§10):** Argon2id, JWT + rotating refresh, RBAC, upload validation,
  audit logs present; 2FA, Redis sessions/rate limits, security headers/CSRF
  evidence, breached-password check, and min-length-10 passwords absent.
- **Classroom/events/payments/certificates (§11):** P2P classroom + events +
  payments + certificate codes present in part; SFU/coturn services, recording,
  whiteboard, 70% attendance, certificate PDF/QR, and refund-policy automation absent.
- **Build plan/testing (§§12–13):** work was not executed as PH-0..PH-9 with
  phase reports/approvals (R-17); backend tests: 14 test files, 123 `def test_`
  by grep at snapshot (incl. 9 in `test_blueprint_v2_ai_api.py` and 16 in
  `test_v2_payments_llm.py` covering live-key refusal, webhook signatures,
  wallet callbacks, and LLM fallback),
  frontend Playwright e2e: 4 spec files; no Vitest/RTL/axe, no CI config found,
  Docker/PostgreSQL/Redis stack unrun in the build VM per `docs/TESTING.md`.
- **Seed/datasets (Appendix B):** demo seed exists (`backend/app/seed.py`);
  no `seed_items.py`/`seed_topics.py`, 150-item bank, topic graph seed,
  OULAD/stress datasets, or arXiv ingestion evidenced; synthetic-data labelling
  is present in admin dataset flow.
- **Env vars (Appendix C):** most names differ (`JWT_SECRET` present;
  `MH_ENCRYPTION_KEY`, `REFRESH_COOKIE_SECURE`, `EMBEDDING_MODEL`,
  `ADMIN_SEED_EMAIL` absent; LLM/payment/TURN/SFU vars present under
  `LLM_*`/`AI_LLM_*`, `STRIPE_*`, `EASYPAISA_*`, `JAZZCASH_*`, `LIVEKIT_*`).

## Priority order to close the gap

1. Safety/privacy: R-04 encrypted `mental_health` storage, R-16 DOB collection
   + gate, verified crisis contacts + `/crisis` page, consent default false.
2. Auth: 2FA (API-004/SCR-P04), verify/reset landing pages, `/signup/[role]`
   (fix broken onboarding links), DELETE `/me`, admin invitations.
3. Canonical API honesty: remove hardcoded terms/targets (API-040/042/141),
   implement API-022/041/074/076/084/086/112/125, server-side RAG scope for
   API-080, persist API-130 settings.
4. Screens: replace thin list pages/wrappers for S08/S13/S18/E03–E10/Y03–Y04/
   A02–A06 with spec content; add SCR-P07.
5. AI evaluation: item bank + calibration, recommender NDCG, RAG Recall@5,
   AI-04/AI-05 training or keep NOT_TRAINED; fix registry `integrated` labels.
6. Infra: Redis-backed sessions/rate limits/leaderboard, coturn/LiveKit
   services, CI with migration up/down + secret scan + axe, phase reports.
