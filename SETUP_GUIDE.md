# SkillBridge AI — Blueprint v2 Setup Guide

Exact Blueprint v2 build (52-page PDF, 15 Dec 2026) with real API and real
payment gateway integration as ordered. Defaults are safe: LLM off until you
add a key, payments in test/sandbox mode until you add your own keys and
explicitly enable live mode. **No real keys are included in this ZIP.**

## 1. What you need
- Docker Desktop (recommended) OR Python 3.11+ and Node 20+ for non-Docker dev.
- Optional accounts you create yourself: an LLM provider (OpenAI-compatible
  or Google Gemini), Stripe, and/or Easypaisa/JazzCash merchant accounts.

## 2. Docker path (recommended)
```bash
unzip SkillBridge_AI_Blueprint_v2_Final.zip
cd skillbridge-ai-v2
cp .env.example .env        # edit secrets, see table below
docker compose up --build
```
- Frontend: http://localhost:3000  Backend API: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health
- Development startup seeds demo roles, four verified teachers, course listings and sample learning content by default (`SEED_DEMO_DATA=true`). Seeding is idempotent; production Compose disables it.
- PostgreSQL (host tools such as DBeaver/pgAdmin): `localhost:5432`, database `skillbridge`, user `skillbridge`, password from `POSTGRES_PASSWORD` in `.env`. The host port is local-only; production Compose keeps PostgreSQL private.
- Backend-to-database URL inside Compose: `postgresql+psycopg://skillbridge:<POSTGRES_PASSWORD>@db:5432/skillbridge`.
- Migrations run via Alembic (`backend/alembic`); seed/demo data is created by
  the backend seed on first start in development.
- Stop: `docker compose down` (add `-v` only if you want to delete data).

## 3. Non-Docker dev path
Backend:
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
cp ../.env.example .env   # set DATABASE_URL (PostgreSQL+pgvector) or sqlite for quick dev
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
Frontend:
```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1 npm run dev
```

## 4. Environment variables (.env — never commit this file)
| Variable | Purpose | Where to get it |
|---|---|---|
| DATABASE_URL | PostgreSQL connection | Docker default works locally |
| POSTGRES_PORT | Local host port for PostgreSQL tools | `5432` (Docker dev override only) |
| FRONTEND_URL | Base URL used to build clickable verification email links | `http://localhost:3000` locally |
| SEED_DEMO_DATA | Create labelled demo accounts, teacher profiles and courses at startup | `true` locally; production override forces `false` |
| REDIS_URL | Redis sessions/cache/leaderboard | Docker default |
| JWT_SECRET | Token signing (long random) | Generate yourself |
| MH_ENCRYPTION_KEY | Mental-health encryption key | Generate yourself, keep secret |
| ADMIN_EMAIL / ADMIN_PASSWORD | First admin (seed only, R-03) | You choose |
| SMTP_HOST/PORT/USER/PASSWORD/FROM | Verification, reset, 2FA, guardian emails | Your mail provider; blank = logged in dev |
| **LLM_ENABLED** | `true` to use real LLM | — |
| **LLM_PROVIDER** | `openai_compatible` or `gemini` | — |
| **LLM_BASE_URL** | e.g. `https://api.openai.com/v1` (OpenAI-compatible only; ignored by Gemini) | Your provider |
| **LLM_API_KEY** | Real key for an OpenAI-compatible endpoint (may be blank for keyless local servers) | Provider dashboard |
| **GEMINI_API_KEY** | Real Google Gemini API key (required when `LLM_PROVIDER=gemini`; never read from `LLM_API_KEY`) | Google AI Studio / Google Cloud |
| **LLM_MODEL** | Model ID for the selected provider (e.g. `gemini-2.5-flash`) | Provider dashboard |
| **LLM_TIMEOUT_SECONDS** | Request timeout in seconds (default `30`) | — |
| EMBEDDING_MODEL | Default paraphrase-multilingual-MiniLM-L12-v2 (384d, DEC-10) | Optional dependency |
| PAYMENT_PROVIDER | `stripe` / `easypaisa` / `jazzcash` / `sandbox` | — |
| PAYMENT_SANDBOX_ENABLED | Local simulated payment endpoint; production override forces `false` | `true` for local demo only |
| **PAYMENTS_LIVE_ENABLED** | `false` = test mode; `true` = live (see §6) | — |
| **STRIPE_SECRET_KEY** | **Test key `sk_test_...` first; live `sk_live_...` only when going live** | Stripe Dashboard → Developers → API keys |
| **STRIPE_WEBHOOK_SECRET** | `whsec_...` | Stripe webhook endpoint / Stripe CLI |
| EASYPAISA_MERCHANT_ID / EASYPAISA_HASH_KEY / EASYPAISA_STORE_ID | Easypaisa merchant credentials | Easypaisa merchant onboarding |
| JAZZCASH_MERCHANT_ID / JAZZCASH_PASSWORD / JAZZCASH_INTEGRITY_SALT | JazzCash merchant credentials | JazzCash merchant onboarding |
| TURN_URL / TURN_SECRET, LIVEKIT_URL/API_KEY/API_SECRET | Classroom NAT/SFU | coturn / LiveKit account |
| NEXT_PUBLIC_API_URL | Browser API base (only public var) | http://localhost:8000/api/v1 |

Choose one LLM route: OpenAI-compatible (`LLM_PROVIDER=openai_compatible` +
`LLM_BASE_URL`, optional `LLM_API_KEY`) or Google Gemini
(`LLM_PROVIDER=gemini` + `GEMINI_API_KEY`); both need `LLM_ENABLED=true` and
`LLM_MODEL`. Legacy `AI_LLM_*` names remain a per-field fallback for older
installs. Docker Compose forwards `GEMINI_API_KEY` to the backend and
email-worker. Provider calls are mocked in tests; no live LLM call is run.

The platform must work with the LLM disabled (DEC-11): explanations use
deterministic templates and the assistant returns cited passages in
retrieval-only mode, clearly labelled.

## 5. Demo accounts (seed/demo only — change/remove in production)
Seed creates demo teachers/student/psychologist (`demo.*@skillbridge.example`,
password in `backend/app/seed.py`, demo only) and the admin from
ADMIN_EMAIL/ADMIN_PASSWORD. Teacher/psychologist/admin logins require the
email 2FA code (in dev with EXPOSE_DEV_TOKENS=true the code is returned in the
API response for testing; never enable that in production).

### Click-through test flow
1. Copy `.env.example` to `.env`; set a strong `POSTGRES_PASSWORD`, `JWT_SECRET`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD`. For local role testing without SMTP, set `EXPOSE_DEV_TOKENS=true` to receive privileged-role 2FA codes in development responses; alternatively configure SMTP and leave it false. Never enable this in production. Run `docker compose up --build -d`, then wait for `http://localhost:8000/api/v1/health` to report healthy services. Demo seeding is enabled by default in development.
2. Admin: sign in with the `ADMIN_EMAIL`/`ADMIN_PASSWORD` from `.env`. Open `/admin/verification` to inspect pending teacher/psychologist/researcher accounts, and `/admin/lms` to review course moderation. The production overlay disables demo seeding and dev tokens.
3. Teacher: sign in as `demo.teacher1@skillbridge.example` through `demo.teacher4@skillbridge.example`; password for each is `DemoPass123`. Their verified profiles and approved listings are visible at `/marketplace`; course owners can manage courses under `/expert/courses`.
4. Student: sign in as `demo.student@skillbridge.example` with `DemoPass123`. Open `/marketplace`, click Dr. Ayesha Khan's profile, then choose **View & enroll** beside **Matric Mathematics crash course** (PKR 18,000). Other one-to-one service listings use **Book this** and create a booking request instead.
5. On the course page, select **Enroll now**, then **Complete sandbox payment to unlock**. The test checkout marks the enrollment active and unlocks lessons. It simulates success only: no card details are used and no money moves. The student can continue from `/student/lms/my-courses`; the teacher can inspect the sandbox transaction at `/expert/earnings`.
6. Other role flows: `demo.psychologist@skillbridge.example` and `demo.researcher@skillbridge.example` both use `DemoPass123`. Psychologist: open `/psychologist/profile` and `/psychologist/availability`; student consultation requests start from `/wellbeing`, then appear at `/psychologist/appointments`. Researcher: open `/researcher/mentorship`; the seeded Demo Student already has a pending mentorship request, and new students can submit one from `/student/research`. `demo.pending.teacher@skillbridge.example` (password `DemoPass123`) is available for admin verification testing; admin uses `/admin/verification` to inspect the pending role queue.

The demo teacher bios, ratings and profile data are labelled sample data, not real people or independently verified credentials. Sandbox purchase validates enrollment/payment state transitions only; to charge real money, configure a live payment provider and complete its merchant onboarding and tests.

## 6. Payments: test → live (R-15 deviation, user-ordered)
Blueprint R-15/DEC-08 said sandbox-only. The official Stripe SDK adapter and
webhook signature handling are implemented and covered by injected-fake tests;
no real Stripe Test Mode checkout/webhook or live payment has been verified.
Local UI checkout remains a simulation. Before using Stripe Test Mode,
configure credentials and complete a real staging test:
1. Start in test mode: PAYMENTS_LIVE_ENABLED=false + Stripe **test** keys.
2. Test checkout with Stripe test cards; verify webhook (below).
3. Go live only when ready: replace with **live** keys AND set
   PAYMENTS_LIVE_ENABLED=true. The config refuses live mode without the flag
   + complete keys, and refuses test/live key mismatches.
4. Easypaisa/JazzCash use the same adapter interface and callback signature
   verification structure, but require your merchant onboarding/credentials
   and provider approval; they were **not live-tested**.
Never enable live payment without explicit operator approval. Verify that your
Stripe merchant account supports PKR presentment before accepting PKR courses.

## Production Startup Guard
Production Compose disables demo seeding, development tokens, and simulated
payment settlement. Backend startup now refuses production configuration with
placeholder/weak JWT or PostgreSQL secrets, HTTP frontend/CORS URLs, or missing
TLS SMTP. Set a real HTTPS `FRONTEND_URL`, exact HTTPS `CORS_ORIGINS`, a
PostgreSQL URL with a unique password of at least 20 characters, a random
`JWT_SECRET` of at least 32 characters, and SMTP host/sender/TLS settings.
Provision the first admin interactively after deployment with
`docker compose exec backend python -m app.cli create-admin --email admin@example.com`;
the CLI prompts for the password without placing it in shell history.

Production rate limits use Redis and fail closed (HTTP 503) if Redis cannot be
reached; local development/tests use an in-memory limiter. Configure protected
Redis/network access and a trusted reverse proxy before exposing the service.

### Stripe webhook (local)
```bash
stripe login
stripe listen --forward-to localhost:8000/api/v1/payments/webhook/stripe
# copy the whsec_... it prints into STRIPE_WEBHOOK_SECRET, restart backend
stripe trigger checkout.session.completed
```

## 7. Run tests
```bash
cd backend && python -m pytest -q
cd frontend && npx tsc --noEmit && npm run lint && npm run build
cd frontend && npm run test:e2e   # Playwright, needs running app
```

## 8. [VERIFY] before any real release
- Crisis helpline names/numbers with partner psychologists (never ship
  unverified numbers; Admin → crisis contacts).
- Screening copy review, guardian-consent wording, ethics approval before
  collecting real wellbeing data, retention period.
- Teacher-reviewed assessment items (seed items are labelled seed/demo;
  pilot needs 150 reviewed items), topic graph with volunteer teachers.
- Model evaluation on held-out data before any accuracy/AI-powered claim
  (R-11); registry currently baseline/NOT_TRAINED where unevaluated.
- Stripe/Easypaisa/JazzCash merchant approval, tax/refund policy, live keys.
- Docker/PostgreSQL/Redis, live LLM, and live payments on your machine
  (could not be run in the build VM — see release report).

## 9. Troubleshooting
- Backend won't start: check .env (JWT_SECRET, DATABASE_URL), ports 3000/8000 free.
- 2FA code not arriving: configure SMTP, or dev-only EXPOSE_DEV_TOKENS=true.
- Payment webhook 400: STRIPE_WEBHOOK_SECRET must match the endpoint/CLI session.
- LLM answers say retrieval-only: set LLM_ENABLED=true + LLM_MODEL, then
  either LLM_PROVIDER=openai_compatible + LLM_BASE_URL (+ LLM_API_KEY if
  needed) or LLM_PROVIDER=gemini + GEMINI_API_KEY.
- Frontend can't reach API: NEXT_PUBLIC_API_URL must end with /api/v1.

## 10. Deviations from the PDF (documented, not silent)
- R-15/DEC-08 overridden by your order: real payments, test-default, live gated.
- NOTE ASSUMPTION versions: Next 16/React 19, Node 24, Python 3.12/3.14 image,
  PostgreSQL 18, Redis 8, Tailwind 4 (kept tested stack instead of downgrading
  to Next 14/Py 3.11/PG15/Redis 7). UUID PKs instead of BIGINT. Repo layout
  frontend/+backend/ instead of apps/+services/. Full list in
  docs/reports/V2_GAP_AUDIT.md.
