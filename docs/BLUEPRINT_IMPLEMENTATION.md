# Blueprint Implementation Map

How the SkillBridge AI UI/UX & System Workflow Blueprint maps onto this
codebase. Backend rows are exact (verified against the routers); frontend
rows are the implemented routes (verified by tsc/eslint/next build and live smoke test; see README).

Legend: **Real** = backed by real DB/API logic. **Placeholder** = fake
API / fake ML layer, labelled `is_fake: true` in every response
(see `docs/REPLACE_FAKE_API_AND_ML_MODEL.md`).

## Screens / flows → routes

| Blueprint screen / flow | Frontend route (planned) | Backend (all under `/api/v1`) | Status |
|---|---|---|---|
| Landing / home | `/` | — (static/marketing) | frontend (see README) |
| Join / choose your role | `/join` | — (links into register) | frontend (see README) |
| Register (student/teacher/psychologist) | `/register?role=STUDENT\|TEACHER\|PSYCHOLOGIST` | `POST /auth/register` | **Real.** `role=ADMIN` is rejected with HTTP 403 — admins are provisioned by seed, never self-registered |
| Login | `/login` | `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` | **Real** (JWT + refresh rotation) |
| Forgot / reset password | `/forgot-password` | `POST /auth/forgot-password`, `POST /auth/reset-password` | **Real**; email delivery is logged-only until `SMTP_*` is configured (never faked as sent) |
| Email verification | (from register) | `POST /auth/verify-email`, `POST /auth/resend-verification` | **Real** (same SMTP note) |
| Student dashboard | `/dashboard/student` | dashboards/learning/students routers, `GET /auth/me`, `PUT /auth/me/student-profile` | **Real**; any predicted-progress widget is **Placeholder** (`POST /ai/fake/predict-performance`) |
| Teacher dashboard | `/dashboard/teacher` | teachers/classroom/booking routers | **Real** |
| Psychologist dashboard | `/dashboard/psychologist` | wellbeing router | **Real** |
| Admin | `/admin` | `/admin/*` router | **Real**; account provisioned via `ADMIN_EMAIL`/`ADMIN_PASSWORD` seed only |
| Marketplace / find a teacher | `/marketplace`, `/teachers`, `/teachers/[id]` | `/marketplace/*`, `/teachers/*`, `/bookings/*` | **Real**; recommendation *ranking* via fake scorer is **Placeholder** (`POST /ai/fake/recommendations/score`) — the existing `/ai/*` recommendation engine is the real baseline |
| Courses / learning | `/courses`, `/courses/[id]`, `/learning-path`, `/progress` | learning router (courses, lessons, enrollments, assessments) | **Real**; external catalogue suggestions are **Placeholder** (`GET /ai/fake/course-catalogue`) |
| Assessments / adaptive testing | `/assessments`, `/assessments/[id]`, `/adaptive` | learning router + `/ai/*` adaptive endpoints | **Real** baseline (IRT in `adaptive_learning/irt.py`); `POST /ai/fake/adaptive/next-difficulty` is the **Placeholder** difficulty rule |
| AI assistant | `/assistant` | `/ai/*` router | **Real** pipeline; with no `AI_LLM_*` provider configured it runs in a clearly labelled deterministic fallback (pre-existing behaviour) |
| Classroom | `/classroom`, `/classroom/[id]` | `/classroom/*` | **Real** WebRTC; STUN-only until `WEBRTC_TURN_*`/SFU configured (labelled in UI) |
| Gamification / rewards | `/gamification`, `/rewards` | learning/dashboards routers (XP, streaks, leaderboard) | **Real** |
| Wellbeing | `/wellbeing` | `/wellbeing/*` | **Real**; crisis contacts from `CRISIS_CONTACTS` env |
| Notifications | `/notifications` | `/notifications/*` | **Real** in-app; email delivery status **Placeholder** (`GET /ai/fake/notifications/status`) |
| Payments | (booking checkout) | `/payments/*` | **Sandbox only** (`PAYMENT_SANDBOX_ENABLED`) — no real processing, no card data |
| Research | `/research` | `/research/*` | **Real** |
| Profile / settings | `/profile`, `/settings` | `GET/PATCH /auth/me`, `PUT /auth/me/student-profile`, `POST /auth/me/avatar` | **Real** for existing columns; extra blueprint onboarding fields are **Placeholder** echo (`POST /ai/fake/onboarding/extra-fields`, `persisted: false`) |
| Career guidance | (dashboard widget) | `GET /ai/fake/career-guidance?interest=...` | **Placeholder** |
| Fake-layer status | (dev/diagnostics) | `GET /ai/fake/status` (public, no secrets) | **Placeholder** layer self-report |
| Support / static pages | `/support`, `/about`, `/contact`, `/how-it-works`, `/services`, `/privacy`, `/terms` | — | frontend (see README) |

## Every placeholder in this build

1. **Fake ML model** — `backend/app/modules/ai/fake_ml_model.py`
   (`model_version: "fake-v0-placeholder"`): performance prediction,
   recommendation scoring, adaptive next-difficulty. Deterministic rules,
   no training data. Replace: `ML_MODEL_PROVIDER=real` + `ML_MODEL_PATH`
   joblib artifact (guide: `docs/REPLACE_FAKE_API_AND_ML_MODEL.md`).
2. **Fake API** — `backend/app/modules/ai/fake_api.py` +
   `fake_router.py` (`/api/v1/ai/fake/*`): onboarding extra-field echo
   (not persisted), career guidance, external course catalogue,
   notification/email status, progress prediction wrapper. Replace per
   the table in the replacement guide; disable with
   `FAKE_API_ENABLED=false` (503 except public status).
3. **Frontend fake-API mirror** — `NEXT_PUBLIC_FAKE_API_ENABLED`
   (frontend agent's layer; see README).
4. **Pre-existing labelled fallbacks** (not new in this build): AI
   assistant deterministic fallback when `AI_LLM_*` is unset; hashing
   embeddings (`AI_EMBEDDING_PROVIDER=hashing`); sandbox payments;
   logged-only email when `SMTP_HOST` is unset; STUN-only WebRTC when
   TURN/SFU is unset; performance-prediction API returning
   `NOT_TRAINED`/`prediction: null` when no deployed model exists.

## Backend verification

- Admin self-registration: `POST /api/v1/auth/register` with
  `role: "ADMIN"` → HTTP 403, no account created (test:
  `test_admin_self_registration_rejected`).
- Fake layer labelling/determinism/disabled behaviour:
  `backend/tests/test_fake_api_ml.py`.
