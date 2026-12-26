# SkillBridge AI — Phase 07 AI Teaching Assistant

Phase 01 implements the **approved reference design** as the single source of
truth for the visual identity: deep navy (`#020b2e`) with electric blue / cyan
glow, white and light-blue surfaces, rounded cards, glowing borders, Lucide
icons, and smooth (reduced-motion-safe) animations on **every** screen. No
alternative theme, no per-role themes, no generic dashboard template.

> Scope: Phase 06, extending Phase 01 (exact UI), Phase 02 (role
> dashboards/profile management), Phase 03 (student onboarding +
> adaptive assessment), Phase 04 (hybrid recommendations + learning
> path), Phase 05 (gamification) and Phase 06 (LMS). Phase 8 was
> not started.
> This build reuses the
> existing tested SkillBridge AI backend (FastAPI + SQLAlchemy + PostgreSQL,
> JWT auth, RBAC, admin verification, bookings, learning, wellbeing) and adds
> the missing **Researcher / Mentor** role as a first-class backend role.


## Phase 07 — AI Teaching Assistant (new)

Course-grounded AI assistant in the approved reference design (navy hero,
conversations rail, chat, quick prompts / study tools / real learning
stats). Audit/contract: `docs/PHASE07_AUDIT.md`; architecture:
`docs/AI_ARCHITECTURE.md` (Phase 07 addendum); retrieval evaluation:
`docs/PHASE07_EVALUATION.md`; tests: `docs/PHASE07_TEST_REPORT.md`
(pytest 236 passed, browser smoke 33/33 on SQLite/Firefox).

| Screen | Route | Notes |
|---|---|---|
| Student assistant | `/student/assistant` (`/assistant` redirects here) | Hero + honest provider badge, conversations (new/rename/search/delete/clear), chat with explanation modes (beginner/simple/detailed/technical/step-by-step/example-based), course context, citation cards, follow-ups, feedback, regenerate, code attach (static explanation, never executed), quick prompts, AI study tools, real learning stats |
| Study tools | same page, AI Study Tools section | Notes / flashcards (flip) / summary / revision plan / mind-map outline / terminology, saved list, Markdown download; practice quizzes (beginner/intermediate/advanced; mixed/MCQ/true-false/short-answer/conceptual) graded separately from course marks, XP via the Phase 05 ledger once per set with a daily cap; learning insights computed from real records with evidence |
| Assignment guidance | `/student/assistant?assignment_id=…&course_id=…` | Deep-linked from LMS assignments; teacher policy enforced (`allowed` / `concepts_only` default / `not_allowed` → 403 policy message in the UI); complete submittable work is refused with integrity guidance |
| Teacher AI controls | `/expert/ai-assistant` | Per-course knowledge documents (upload PDF/TXT/MD/PPTX/DOCX, AI-accessible toggle, reindex, delete), re-index course content, course AI instructions + enable toggle, assignment AI policies, aggregate FAQ topics (only ≥3 students or ≥5 asks; no individual conversations), aggregate usage |
| Admin AI console | `/admin/ai` (`/admin/ai-assistant` redirects here) | Provider status (never any key), temperature/max-tokens/daily quota, feature toggles (chat/study/practice/insights/programming/assignment_guidance), usage totals/by-agent/by-day, recent errors, search-index health |

Backend: 34 operations under `/api/v1/phase07`; migration
`f7a8b9c0d1e2` adds knowledge documents/chunks, study materials, practice
sets/questions/attempts, usage records (no message text), non-secret AI
config, course AI settings and assignment policies, and extends the
existing conversation/message tables. Retrieval is ACL-first (enrolled /
owned / public material only, `ai_accessible` and course AI settings
enforced); enrolled courses auto-index on first use, so seeded demo
content answers with citations without a manual step.

### Provider setup (optional) and fallback honesty

**No provider is configured by default and none was configured for this
delivery.** With no keys, chat/study/practice run in labelled
course-grounded extractive mode ("Course-grounded mode — AI provider not
configured" in the UI): answers are built only from retrieved authorized
course chunks with real citations, and insufficient material is said
plainly with zero citations. Embeddings fall back to a labelled lexical
hashing baseline (not semantic). Nothing is canned or invented.

Two real LLM adapters are supported. Put credentials in `.env` only
(never in the admin UI or database; the API never returns a key), then
restart the backend. Both route through the same provider interface, share
`LLM_MODEL` and `LLM_TIMEOUT_SECONDS`, and require `LLM_ENABLED=true`.
Errors, timeouts and missing packages are reported without echoing the key
and fall back to the labelled grounded mode.

**Option A — OpenAI-compatible** (existing `/chat/completions` adapter:
OpenAI, gateways, or local Ollama/LM Studio/vLLM; `LLM_API_KEY` may be
blank for keyless local endpoints):

```bash
LLM_ENABLED=true
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=<your key>
LLM_MODEL=<your model>
```

**Option B — Google Gemini** (official `google-genai` SDK; ignores
`LLM_BASE_URL`; reads `GEMINI_API_KEY` only, never `LLM_API_KEY` or legacy
`AI_LLM_API_KEY`):

```bash
LLM_ENABLED=true
LLM_PROVIDER=gemini
GEMINI_API_KEY=<your key>
LLM_MODEL=gemini-2.5-flash   # or another model available to your key
```

Legacy `AI_LLM_PROVIDER/BASE_URL/API_KEY/MODEL/TIMEOUT_SECONDS` names are
still honoured as per-field fallbacks when the matching `LLM_*` value is
blank. Docker Compose forwards `LLM_*` and `GEMINI_API_KEY` to the backend
and email-worker services.

```bash
# Optional semantic embeddings (OpenAI-compatible /embeddings):
EMBEDDING_PROVIDER=openai_compatible
EMBEDDING_BASE_URL=https://api.openai.com/v1
EMBEDDING_API_KEY=<your key>
EMBEDDING_MODEL=<your embedding model>
# Optional limits:
PHASE07_DAILY_QUOTA=50
PHASE07_PRACTICE_XP_DAILY_CAP=50
```

After updating dependencies, rebuild the backend image
(`docker compose up -d --build backend email-worker`) and re-index courses
(teacher page or `POST /api/v1/phase07/teacher/courses/{id}/reindex-course`)
when switching embedding models so chunks are embedded in the new vector
space. Provider errors/timeouts are recorded in usage and answered with
the labelled grounded fallback — never a fake model reply. Both adapters
are covered by mocked tests (HTTP and official SDK shapes; no real network
or paid API calls). Live LLM/embedding calls were **not run** for this
delivery (no keys); a selected provider with a missing key or model reports
`AI Provider Not Configured` and stays on the labelled fallback.

### Run / migrate (Phase 07)

```bash
cd backend
alembic upgrade head        # applies f7a8b9c0d1e2 (Phase 07 tables)
python -m app.seed          # idempotent demo data incl. demo Python course
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Phase 06 — Virtual classroom & LMS

Complete course delivery on the existing course/enrolment/XP/payment
systems: teacher course builder (modules, lessons, materials, pricing,
prerequisites, completion rules), student catalog + player, assignments,
quizzes (MCQ / true-false / short answer with manual grading),
discussions, announcements, live classes, attendance, analytics and
verifiable PDF certificates. Contract: `docs/PHASE06_API.md`; audit:
`docs/PHASE06_AUDIT.md`; tests: `docs/PHASE06_TEST_REPORT.md`
(pytest 214 passed, browser smoke 38/38 on SQLite/Firefox).

| Screen | Route | Notes |
|---|---|---|
| Learning home | `/student/lms` | Continue hero + progress ring, enrolled/completed/hours/XP, My Courses, upcoming live classes, pending assignments, recent quizzes, attendance |
| Catalog + detail | `/student/lms/catalog`, `/student/lms/courses/[id]` | Search/category/difficulty/price/language/sort, curriculum preview, free enrol or labelled SANDBOX checkout |
| Course player | `/student/lms/courses/[id]/learn` | Module/lesson ticks, mp4/embed/text/PDF/file/external lessons, Info/Resources/Discussion/Notes tabs, mark complete, prev/next, resume + heartbeat |
| Live classes | `/student/lms/live-classes` | Upcoming/past, join window gating, recordings, attendance |
| Assignments / quizzes | `/student/lms/assignments`, `/student/lms/quizzes` | Tabs + summary ring, submit/update, marks/feedback; timed attempts, results |
| Certificates / discussions / progress | `/student/lms/certificates`, `/student/lms/discussions`, `/student/lms/progress` | PDF download + verify link; threads/replies/report; attendance + learning hours |
| Teacher LMS | `/expert/lms`, `/expert/lms/courses/new`, `/expert/lms/courses/[id]` | Create/edit, curriculum builder + reorder, materials upload, preview + publish validation, roster, live classes + attendance marking, assignments/quizzes/announcements/analytics |
| Admin LMS | `/admin/lms` | Course review approve/reject/suspend/restore, categories CRUD, reported queue, enrolment/assignment/live overviews, analytics, certificate revoke |
| Public verification | `/verify-certificate/[id]` | Valid/revoked/not-found states, no login |

Backend: 126 endpoints under `/api/v1/lms`. **Honesty:** live classes use
a teacher-supplied external meeting link (Google Meet/Zoom/Teams) — there
is no fake in-app video; the env meeting-provider adapter reports
`not_configured` until real provider credentials are set, and joining a
class never marks attendance (the teacher marks it). Paid enrolment is
labelled SANDBOX checkout until live payment keys are configured. Demo
seed content is labelled demo; course ratings render only when real
ratings exist. Student/teacher dashboards include LMS summary sections.

## Phase 05 — Gamification & student engagement

XP, levels, badges, daily/weekly challenges, learning streaks,
leaderboards, rewards and engagement analytics, all driven by verified
learning activity (Phase 03 assessments, Phase 04 milestones, lessons,
courses, study sessions). One XP ledger (`xp_events`) remains the single
source of truth; there is no endpoint to grant XP manually. Rules:
`docs/GAMIFICATION_RULES.md`; audit: `docs/PHASE05_AUDIT.md`; tests:
`docs/PHASE05_TEST_REPORT.md` (pytest 187 passed, browser smoke 28/28).

| Screen | Route | Notes |
|---|---|---|
| Gamification dashboard | `/student/achievements` | Level shield, total/week XP, streak, badges, active challenges, leaderboard preview, path summary, analytics 7D/30D/all, study session |
| All badges | `/student/achievements/badges` | Earned/locked, category filters, progress |
| Challenges | `/student/challenges` | Daily/weekly/special, progress from real activity, history |
| Leaderboard | `/student/leaderboard` | Global/weekly/monthly/subject/peers, opt-in privacy (default off), alias, pagination |
| Rewards | `/student/rewards` | Frames/titles equip, certificate download (Markdown) |
| XP history | `/student/xp-history` | Ledger with reasons |
| Levels | `/student/levels` | Thresholds and benefits |
| Admin gamification | `/admin/gamification` | XP config, levels, badges/challenges/rewards CRUD, activity, engagement analytics (audit-logged) |

Backend: `/api/v1/phase05/*` (student-only; `admin/*` admin-only).
Migration `d5e6f7a8b9c0` extends `xp_events`/`badges`/`challenges` and
adds 11 tables. (Phase 06 above later added the LMS/virtual classroom;
real-time messaging, mental-health screening, psychologist consultation
and wellbeing analytics remain out of scope.)

## Phase 04 — Hybrid AI recommendations & learning path (new)

Personalized recommendations for teachers, courses, mentors and learning
resources plus a goal-based learning path, driven by the Phase 03 student
profile (onboarding, preferences, adaptive assessment strong/weak areas).

| Screen | Route | Notes |
|---|---|---|
| Recommendation overview | `/student/recommendations` | Welcome banner, profile ring, level/score/path stats, mixed cards, regenerate + request alternatives |
| Recommended teachers | `/student/recommendations/teachers` | Verified only; subject/expertise/price/experience/rating/availability/mode filters, save, compare up to 3, view availability |
| Recommended courses | `/student/recommendations/courses` | Real approved teacher courses + labelled sample catalog |
| Recommended mentors | `/student/recommendations/mentors` | Verified only; express mentorship interest (existing request flow, no booking) |
| Learning resources | `/student/recommendations/resources` | Weak-area resources, free/paid, levels |
| Recommendation details | `/student/recommendations/detail/[kind]/[id]` | Why this recommendation, match ring, score breakdown |
| Saved recommendations | `/student/recommendations/saved` | Saved items across kinds |
| Personalized learning path | `/student/learning-path` | Milestone timeline, skip-proficient, weak-area remediation, progress, Download Plan (Markdown) |

Backend: `/api/v1/phase04/*` (student-only) — `GET /overview`,
`GET /recommendations/{teachers|courses|mentors|resources}`,
`POST /regenerate`, `GET /detail/{kind}/{id}`, `POST /feedback`,
`GET /saved`, `GET|POST /learning-path[/generate]`,
`PATCH /learning-path/milestones/{id}`, `GET /learning-path/download`,
`POST /mentors/{id}/express-interest`, `GET /profile`. Migration
`c9d0e1f2a3b4` adds learning-profile snapshots, sample catalog,
recommendation runs/records, saved, feedback, interaction signals,
learning paths/milestones. Weights configurable via `PHASE04_WEIGHT_*`.

**Honesty:** no trained ML model. Content similarity uses hashing
embeddings (lexical-semantic approximation, not a trained semantic model;
sentence-transformers pluggable via `AI_EMBEDDING_PROVIDER`). Collaborative
filtering uses real interaction signals only and is density-scaled for cold
start. The 24-item "SkillBridge Sample Catalog" is labelled sample data; no
external providers/prices/ratings were invented, and match % is a ranking
score, not a success probability. Docs: `docs/PHASE04_AUDIT.md`,
`docs/RECOMMENDATION_ARCHITECTURE.md`, `docs/RECOMMENDATION_EVALUATION.md`
(simulated fixture metrics), `docs/PHASE04_TEST_REPORT.md` (pytest 161
passed, typecheck/lint/build clean, Playwright smoke 23/23 on
SQLite/Firefox; Docker/PostgreSQL/Redis/live embeddings unrun).

## Phase 03 — Student journey (new)

Exact workflow: Login → Dashboard → Onboarding (Academic → Technical
Background → Learning Interests → Review) → Adaptive Skill Assessment →
Results & Strength/Weakness Analysis → Learning Goals → Budget → Learning
Mode → Availability → Research Preferences → Confirmation → Dashboard.
Brand-new students are routed into onboarding after first login
(**Skip for Now** always returns to the dashboard; resume anytime).

| Screen | Route | Notes |
|---|---|---|
| Student onboarding | `/student/onboarding` | 4-step wizard, draft saved per step, completion %, syncs Phase 02 profile |
| Adaptive assessment | `/student/assessment` | 2PL IRT, 90-question bank (10 categories x 3E/3M/3H), 15-20 items, timer, difficulty pill, progress ring, resume, read-only previous answers |
| Results & skill analysis | `/student/assessment/results` | Score ring, provisional skill level, category bars, strengths/intermediate/weakness, detailed analysis + question review, attempt history |
| Goals & preferences | `/student/preferences` | 6-step wizard with live summary card, draft/resume |
| Updated student dashboard | `/student` | Onboarding/assessment status bars, latest score, learning-goal card, skill-overview rings, quick actions, journey activity |

Backend: `/api/v1/phase03/*` (student-only) — `GET|PUT /onboarding`,
`POST /onboarding/complete`, `GET|PUT /preferences`,
`POST /preferences/complete`, `GET /assessment/bank-info`,
`POST /assessment/start|answer|submit`, `GET /assessment/current|attempts|
attempts/{id}|results`, `GET /journey`. Migration `b8c9d0e1f2a3` adds
`student_onboarding`, `student_preferences`, `skill_questions`,
`skill_attempts`, `skill_responses`, `skill_category_results`. The question
bank seeds idempotently with the normal seed command (and on first
assessment start). Correct answers/explanations are never in API payloads
before an attempt is completed.

**Provisional estimates:** IRT item parameters are assigned by difficulty
band, not calibrated on real response data; theta/level/category scores
are labelled provisional in the UI. See
`docs/ADAPTIVE_ASSESSMENT_MODEL.md` for formulas, thresholds, stopping
rule and the calibration strategy. Audit: `docs/PHASE03_AUDIT.md`.
Test report: `docs/PHASE03_TEST_REPORT.md` (pytest 145 passed, typecheck/
lint/build clean, Playwright smoke 18/18 on SQLite/Firefox; Docker/
PostgreSQL/Redis/SMTP/live calibration unrun).

## Stack

- **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4,
  TanStack Query, Lucide icons (`frontend/`)
- **Backend:** FastAPI, SQLAlchemy 2, Pydantic, Alembic, Argon2 password
  hashing, JWT access + rotating refresh tokens (`backend/`)
- **Database:** PostgreSQL (+ pgvector) via Docker Compose in production;
  SQLite works for local evaluation/tests (portable schema)
- **Cache/queue:** Redis (Docker Compose)
- **Payments / AI providers:** existing optional integrations, test/sandbox
  mode by default — see `.env.example`. Not part of the Phase 01 UI scope.

## Screens (Phase 01 brief)

| # | Screen | Route | Notes |
|---|--------|-------|-------|
| 1 | Landing page | `/` | Exact reference layout: navy hero, feature bar, How It Works, role cards, About, navy footer |
| 2 | Role selection | `/join` (`?role=RESEARCHER` preselects) | Student, Teacher / Expert, Researcher / Mentor, Psychologist |
| 3 | Registration | `/register?role=…` | Full name, email, password (show/hide + strength), role picker, real backend registration |
| 4 | Email verification | `/verify-email` | Instructions with email, status polling, resend, dev-token flow (below) |
| 5 | Login | `/login` | Remember me, forgot password, inline 2FA step for privileged roles |
| – | Forgot / reset password | `/forgot-password`, `/reset-password` | Real token flow; dev token surfaced honestly without SMTP |
| 6 | Student dashboard | `/student` | Sidebar, welcome, My Courses, Achievements, Learning Progress, Continue Learning, Find a Research Mentor, profile |
| 7 | Teacher dashboard | `/expert` | Verification status, Courses & course management, Students, Earnings (sandbox-labelled), teacher profile |
| 8 | Researcher / Mentor dashboard | `/researcher` | Research profile, mentorship requests (accept/decline), research interests, research resources |
| 9 | Psychologist dashboard | `/psychologist` | Verification status, Sessions & consultation management, Clients, Resources, professional profile |
| 10 | Administrator dashboard | `/admin` | Analytics overview, user management (`/admin/users`), verification requests with approve/reject (`/admin/verification`), content management (`/admin/content`), audit logs (`/admin/audit-logs`), system settings (`/admin/settings`) |

Protected routes: unauthenticated users are sent to `/login`; a signed-in user
opening another role's dashboard is redirected to their own dashboard, and the
backend enforces RBAC independently (403). After login each role lands on its
own dashboard. **Admin cannot self-register** (the API returns 403); the admin
account is provisioned by the seed command from `ADMIN_EMAIL`/`ADMIN_PASSWORD`.

### Researcher / Mentor role (new in this build)

The previous codebase had no researcher role, so it was added properly —
not mapped onto teacher:

- `RESEARCHER` value in the `Role` enum (`users.role` is a VARCHAR, so no
  database enum change), `researcher_profiles` and
  `researcher_mentorship_requests` tables, Alembic migration
  `f1a2b3c4d5e6_phase01_researcher_role.py`
- Registration creates a researcher profile; admin verification gates the
  public directory (`GET /api/v1/researchers`, verified only)
- Students request mentorship (`POST /api/v1/researchers/{id}/mentorship-requests`);
  researchers accept/decline from their dashboard; both sides are notified
- Unified admin verification: `GET /api/v1/admin/verification-requests` and
  `POST /api/v1/admin/verification/{teacher|psychologist|researcher}/{id}`
  with `{"decision": "verify" | "reject"}` — audit-logged

### Hero illustration

`frontend/public/hero-illustration.png` is cropped from the approved
reference image you provided (graduation cap, books, glowing platform and
floating icon tiles), with a feathered alpha edge so it melts into the navy
hero at every responsive size. It is not a screenshot of the whole page; all
layout, text, cards and controls are real HTML/CSS.


## Phase 02 — dashboards & profile management

Audit first: see `docs/PHASE02_AUDIT.md` (what already worked, what was
reused, gaps filled). All five dashboards follow the approved showcase:
deep navy sidebar (exact per-role nav, active blue pill, Logout bottom),
white/light-blue surface, topbar with real role-scoped search, notification
bell dropdown with unread badge, avatar/name/role menu, welcome banner with
role tagline, stat cards, blue charts, recent activity + notifications,
green verified / amber pending status. Mobile gets a drawer nav.

**Data honesty:** every number is a real DB query for the signed-in user
(or platform totals for admin). Showcase figures (4,850 users, $8.5K, 85%)
are illustrative and never hardcoded; empty accounts show honest zeros and
empty states. Seed/demo data is labelled demo; teacher earnings are
sandbox transactions only. System health shows real DB/API status and
measured process uptime, never a fake percentage. Psychologist rating is
shown as unavailable (no rating model exists) rather than invented.

| Role | Dashboard | Profile / key pages |
|------|-----------|---------------------|
| Student | `/student` profile-completion ring, courses/assessments/achievements, learning-progress chart, activity, notifications | `/student/profile` (level, institution, interests, goals, avatar), achievements, settings + change password |
| Teacher | `/expert` verification status/banner, courses, students, sandbox earnings chart, rating, Create Course CTA | `/expert/profile` (qualifications, expertise, hourly price, avatar), `/expert/courses/create`, `/expert/availability` weekly editor |
| Researcher/Mentor | `/researcher` verified-mentor status, papers/requests/resources/sessions, interest chips, mentorship chart, accept/decline requests | `/researcher/profile` (background, publications, expertise), interests, mentorship, resources, availability |
| Psychologist | `/psychologist` profile status, sessions/clients/resources, upcoming sessions, quick actions | `/psychologist/profile`, `/psychologist/credentials` (qualifications + license, private), availability |
| Admin | `/admin` real totals per role + pending, recent activity table, verification approve/reject, system health | `/admin/users` + `/admin/students|teachers|mentors|psychologists`, `/admin/verification` detail review, content, settings, audit logs |

**New backend APIs** (`/api/v1/phase02/…`, RBAC enforced server-side):
`GET /dashboard` (role aggregate), `GET|PUT /profile` (all brief fields per
role; cross-role fields → 403), `POST /change-password` (revokes refresh
tokens), `DELETE /avatar` (upload stays `POST /auth/me/avatar`, type/size
validated), `GET|PUT /availability` (weekly slots for teacher/researcher/
psychologist), `GET /search?q=` (role-scoped), admin
`GET /admin/users/{id}` and `GET /admin/verification/{kind}/{id}` (detail
incl. qualifications/license/publications/credentials, audit-logged).
Verification **reject requires a reason**; it is stored on the profile,
sent to the professional as a notification, and audit-logged. Notifications
are created for verification decisions, mentorship request/decision, and
account-status changes; list/unread/mark-read/mark-all in the bell + page.

**Privacy:** psychologist license appears only in their own profile and the
admin verification detail — never in user lists, search, or public pages.
Admins cannot access mental-health screening data through any API (covered
by regression tests).

**Migration:** Alembic `a7b8c9d0e1f2` (on top of Phase 01 `f1a2b3c4d5e6`)
adds teacher `hourly_price_pkr`/`expertise`, researcher
`publications`/`academic_background`/`weekly_availability`, psychologist
`qualifications`/`verification_note`/`weekly_availability`. Upgrade from a
Phase 01 database with existing rows is tested; run `alembic upgrade head`
after updating.

Phase 02 screenshots: `docs/screenshots/phase02/` (five dashboards,
student profile, admin verification + reject-reason, student/admin mobile).

## Quick start — Docker (recommended, PostgreSQL + Redis)

```bash
cp .env.example .env        # then change every secret in .env
docker compose up --build
```

- Frontend: http://localhost:3000 · Backend API: http://localhost:8000/api/v1
- Run migrations + seed inside the backend container:
  `docker compose exec backend alembic upgrade head`
  `docker compose exec backend python -m app.seed`

## Quick start — local dev without Docker (SQLite)

Backend (Python 3.12+):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL="sqlite:///./skillbridge-dev.db"
export STORAGE_DIR="./storage"
export JWT_SECRET="change-me-local-dev-secret-0123456789"
export EXPOSE_DEV_TOKENS=true
export ADMIN_EMAIL="admin@skillbridge.example"
export ADMIN_PASSWORD="AdminPass123"
export CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000"
python - <<'PY'
from app.db.session import Base, engine, SessionLocal
import app.main  # noqa: F401  (registers every model table)
from app.seed import (seed, seed_phase2, seed_phase3, seed_phase04,
                      seed_phase05, seed_phase06)
Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    seed(db); seed_phase2(db); seed_phase3(db)
    seed_phase04(db); seed_phase05(db); seed_phase06(db)
PY
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend (Node 20+), in a second terminal:

```bash
cd frontend
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1 npm run build
npm run start -- -p 3000
# or for development: npm run dev
```

Open http://localhost:3000 (use `localhost`, or add your origin to
`CORS_ORIGINS` — a mismatched origin is the most common local setup error).

## Demo / seed accounts (local development only)

Created by `python -m app.seed`. **Change or delete every one of these
before any real deployment.** Demo data is clearly labelled in the UI/seed
(teacher ratings, courses, the mentorship request, etc. are seed data, not
real users or real earnings; teacher earnings show sandbox transactions only).

| Role | Email | Password |
|------|-------|----------|
| Administrator | value of `ADMIN_EMAIL` (example: `admin@skillbridge.example`) | value of `ADMIN_PASSWORD` (example: `AdminPass123`) |
| Student | `demo.student@skillbridge.example` | `DemoPass123` |
| Teacher / Expert | `demo.teacher1@skillbridge.example` (also teacher2–4) | `DemoPass123` |
| Researcher / Mentor | `demo.researcher@skillbridge.example` | `DemoPass123` |
| Psychologist | `demo.psychologist@skillbridge.example` | `DemoPass123` |
| Pending teacher (for admin approval demo) | `demo.pending.teacher@skillbridge.example` | `DemoPass123` |
| Pending psychologist | `demo.pending.psychologist@skillbridge.example` | `DemoPass123` |
| Pending researcher | `demo.pending.researcher@skillbridge.example` | `DemoPass123` |

Teacher, researcher, psychologist and admin logins require a one-time 2FA
code. With SMTP configured it arrives by email; in local dev with
`EXPOSE_DEV_TOKENS=true` the code is shown on the login screen, clearly
labelled as development mode.

## Email delivery, verification & password reset (dev flow)

- With `SMTP_HOST` (+ port/user/password) configured, auth, notification and
  receipt emails are **queued** in the `email_deliveries` ledger with their
  template context encrypted at rest, then delivered by the background email
  worker (`python -m app.worker`, or the `email-worker` Docker Compose
  service). The worker retries transient SMTP failures with exponential
  backoff, recovers expired worker leases, and clears encrypted payloads on
  every terminal state. SMTP TLS always verifies the server certificate and
  hostname via `ssl.create_default_context()` (optional `SMTP_CA_FILE`);
  credentials are refused on unencrypted connections.
- API responses keep `verification_email_sent` / `email_sent` (true only when
  an idempotent duplicate was already SMTP-accepted; normally false on first
  request) and add `verification_email_queued` / `email_queued`
  (`true` = accepted by the reliable queue). The UI treats either flag as
  dispatch.
- Without SMTP, **no email is sent or queued and the UI says so plainly**: the
  delivery row is recorded as `failed` with `SMTP not configured` and no
  payload. With `EXPOSE_DEV_TOKENS=true` (local dev only — always ignored in
  production) the API returns the verification/reset token and the UI
  pre-fills it, labelled "Development mode". Resend
  (`POST /api/v1/auth/resend-verification`) works the same way.
- Verification links use `/verify-email?token=…`; reset links use
  `/reset-password?token=…`. Tokens and OTP codes are never stored in
  plaintext in delivery rows or logs; tokens are hashed at rest, expire, and
  are single-use; resetting a password revokes all refresh tokens.
- Delivery statuses: `queued → processing → sent` (SMTP accepted) or
  `retrying → failed`; signed provider webhooks
  (`POST /api/v1/email/webhook/{generic|resend|mailgun}`) move `sent` rows to
  `delivered` / `bounced` / `complained` after signature, timestamp and
  deduplication checks. Admin ledger: `/admin/emails` (`GET
  /api/v1/admin/email-deliveries`), webhook ledger: `GET
  /api/v1/admin/webhook-events`.

## Environment variables

See `.env.example` (root, Docker) and `backend/.env.example`. Key ones:
`DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS`, `EXPOSE_DEV_TOKENS`,
`SMTP_*` / `SMTP_CA_FILE`, `EMAIL_PAYLOAD_KEY`, `EMAIL_MAX_ATTEMPTS`,
`EMAIL_RETRY_BASE_SECONDS`, `EMAIL_RETRY_MAX_SECONDS`, `EMAIL_WORKER_*`,
`EMAIL_WEBHOOK_SECRET` / `RESEND_WEBHOOK_SECRET` /
`MAILGUN_WEBHOOK_SIGNING_KEY`, `ADMIN_EMAIL` / `ADMIN_PASSWORD` /
`ADMIN_NAME`, `NEXT_PUBLIC_API_URL` (frontend, baked at build time),
`SENTRY_DSN`, `NEXT_PUBLIC_SENTRY_DSN`, `SENTRY_ENVIRONMENT`,
`SENTRY_RELEASE`, `SENTRY_AUTH_TOKEN` (build-only, secret).
`EMAIL_PAYLOAD_KEY` (32+ chars) is recommended in production; when blank the
payload key is derived from `JWT_SECRET` (so keep `JWT_SECRET` stable and
secret). Optional AI/payment provider keys are documented in `.env.example`;
select the LLM with `LLM_PROVIDER=openai_compatible` (+ `LLM_BASE_URL`,
optional `LLM_API_KEY`) or `LLM_PROVIDER=gemini` (+ `GEMINI_API_KEY`),
with shared `LLM_MODEL`; blank/disabled = labelled fallback/sandbox, live
payments require `PAYMENTS_LIVE_ENABLED=true` plus your own live keys.

## Sentry monitoring

Errors, tracing, structured logs, profiling, and Session Replay are wired for
both apps, with one Sentry project per platform (`skillbridge-ai-backend` for
FastAPI + email worker, `skillbridge-ai-frontend` for Next.js):

- **Backend:** `sentry-sdk` initializes once in `backend/app/core/sentry.py`
  from `app/main.py` and `app/worker.py`: FastAPI, SQLAlchemy, Redis, httpx,
  Google Gen AI, logging (Sentry Logs), and continuous profiling. Stack-frame
  local variables are disabled to avoid huge events and leaking secrets.
- **Frontend:** `@sentry/nextjs` initializes in
  `frontend/src/instrumentation-client.ts` (browser, Session Replay with
  text/media/inputs masked by default, console logs) and
  `frontend/src/sentry.server.config.ts` via `frontend/src/instrumentation.ts`
  (server/route errors via `onRequestError`), plus
  `frontend/src/app/global-error.tsx`. Source maps are generated and uploaded
  during `npm run build` using `SENTRY_AUTH_TOKEN` (already configured for
  local builds via gitignored `frontend/.env.local`; never commit it).
- **Sampling:** development samples 100% of traces/profiles and 100% of replay
  sessions; production (`docker-compose.prod.yml`) samples 10% of
  traces/profiles and 10% of replay sessions, and 100% of sessions with an
  error. `SENTRY_ENVIRONMENT` is `production` in the prod compose override and
  `development` locally.
- **Release:** `SENTRY_RELEASE` (default `skillbridge-ai@1.0.0`) tags backend,
  worker, and frontend events; change it per deploy (version or commit SHA)
  so issues and uploaded source maps match the deployed build.
- **Tests:** `backend/tests/conftest.py` forces `SENTRY_DSN` blank so tests
  don't send events to the real Sentry projects.

## Tests & quality gate (run for this delivery)

```bash
cd backend && python -m pytest -q
# 295 passed (full backend suite incl. 11 transactional-email hardening tests
# in tests/test_email_delivery_hardening.py, 26 mocked Gemini provider /
# chat-fallback tests in tests/test_gemini_llm_provider.py and
# test_phase07_ai_assistant.py, migration upgrade/downgrade test included).
# Real external SMTP/webhook/provider calls are not covered without
# provider credentials.

cd frontend && npm run typecheck && npm run lint && npm run build
# typecheck clean; lint 0 errors (2 pre-existing no-img-element warnings
# in phase03.tsx); production build succeeds incl. /student/assistant,
# /expert/ai-assistant, /admin/ai (+ /assistant, /admin/ai-assistant
# redirects).

# Browser smoke + screenshots (backend seeded on :8000 with
# EXPOSE_DEV_TOKENS=true, frontend production server on :3000):
node frontend/scripts/phase07-smoke.mjs
# 33/33 checks: student grounded chat + citations on the seeded demo
# Python course, mode switch, quick prompt, conversation lifecycle, code
# explanation, study notes + flashcards flip, practice score + XP,
# insights, assignment guidance then teacher-set not_allowed 403;
# teacher knowledge upload/toggle/reindex, FAQ aggregate, usage; admin
# status/usage/index health with no key shown; mobile 390px no
# overflow; Phase 1-6 regression spots. Screenshots in
# docs/screenshots/phase07/. Phase 06 smoke (38/38) still works:
node frontend/scripts/phase06-smoke.mjs
# 38/38 checks: teacher creates course/module/lessons/assignment/quiz/
# live class and publishes; student enrols, completes lessons (XP),
# notes, discussion + reply, submits assignment, passes quiz, join
# gating; teacher evaluates + marks attendance; student sees marks,
# completes course, downloads certificate PDF, public verify valid +
# invalid; admin LMS + categories; mobile no overflow; Phase 1-5
# regression spots (landing, student dashboard, achievements,
# recommendations). Screenshots land in docs/screenshots/phase06/.
# (Earlier phase smoke scripts in frontend/scripts/ still work too.)
```

Screenshots of every Phase 01 screen are in `docs/screenshots/`
(landing desktop/mobile/full, role selection, register, email verification,
login, forgot password, and all five dashboards + admin verification).

### Honestly unrun / unverified in this environment

- **Docker / PostgreSQL / Redis were not run** (no Docker in the build VM).
  The app was run and tested on SQLite, which the schema supports; the
  Docker Compose stack and Alembic migrations against PostgreSQL still need
  a first run on your machine (`docker compose up --build`, then
  `alembic upgrade head`).
- **Live SMTP was not tested** (no mail server/credentials). The dev-token
  flow above is what was exercised end to end.
- **Live payments / live LLM providers were not tested** (no keys); they
  remain in test/sandbox/fallback mode by default.
- Browser smoke used Firefox via Playwright (Chromium was unavailable in the
  VM); layout uses standard CSS, but a quick Chrome check on your machine is
  still worthwhile.

## Project layout

```
backend/    FastAPI app (app/modules/*), Alembic migrations, tests, seed
frontend/   Next.js app (src/app/* routes, src/components/*, src/lib/*)
docs/       Architecture/API docs inherited from the base codebase + screenshots/
docker-compose.yml (+ override/prod variants)
```

Inherited deeper docs (`docs/ARCHITECTURE.md`, `docs/API.md`,
`SETUP_GUIDE.md`, …) describe the base platform this Phase 01 UI sits on;
where they describe the older light theme or three-role signup, this README
and the reference design win.
