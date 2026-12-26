# SkillBridge AI — Production Deployment & Operations Checklist

This guide covers deploying the hardened SkillBridge AI stack outside local
development. It does **not** replace a security review or penetration test.
Items marked **BLOCKED** require operator-supplied credentials or infrastructure
that is not available in this repository.

## 1. What is already hardened in code

- Production config refuses to start with: `EXPOSE_DEV_TOKENS=true`,
  `REQUIRE_2FA_PRIVILEGED=false`, `PAYMENT_SANDBOX_ENABLED=true`, placeholder/short
  `JWT_SECRET`, non-PostgreSQL DB URLs, weak/default DB passwords, non-HTTPS
  `FRONTEND_URL` or `CORS_ORIGINS`, or missing SMTP/TLS settings.
  See `backend/app/core/config.py`.
- `docker-compose.prod.yml` forces `ENVIRONMENT=production`, disables demo
  seeding, dev tokens, sandbox payments and live payments, keeps 2FA on, binds
  backend/frontend ports to `127.0.0.1` only, and runs `email-worker` in
  production mode with the same database/SMTP/queue configuration.
- Auth & transactional email: branded HTML + text templates queued
  asynchronously in `email_deliveries` (encrypted template context at rest,
  cleared on terminal states) and delivered by the `email-worker` service with
  bounded exponential backoff, atomic claims, lease recovery and sanitized
  errors. SMTP TLS always verifies certificate + hostname via
  `ssl.create_default_context()` (optional `SMTP_CA_FILE`); credentials over
  plaintext are refused. Single-use expiring verification/reset tokens, OTP
  email 2FA for teacher / psychologist / researcher / admin, hashed OTP with
  5-attempt lockout, rotating refresh sessions with listing/revocation,
  session revocation on password reset and account suspension, Redis-backed
  rate limits. `EXPOSE_DEV_TOKENS` is always treated as false in production
  (startup refuses it), including the blueprint consent flow.
- Email status tracking & webhooks: admin ledger (`/admin/emails`,
  `GET /api/v1/admin/email-deliveries`) covers `queued → processing →
  sent/retrying/failed` plus provider-confirmed `delivered / bounced /
  complained`. Signed webhooks at
  `POST /api/v1/email/webhook/{generic|resend|mailgun}` verify raw-body
  HMAC signatures, timestamp tolerance and body size before updating a
  delivery and deduplicating in `webhook_events`. No tokens, bodies or
  passwords are stored/logged in plaintext.
- Payments: Stripe Checkout via official SDK, signed webhook verification,
  webhook idempotency ledger, duplicate/refund/failed/delayed event handling,
  return-URL allow-listing, branded receipts/refund emails. **No card data is
  stored.** Sandbox settlement is dev-only and refused in production.
- Email delivery ledger + admin monitoring pages (`/admin/payments`,
  `/admin/emails`, `/admin/webhooks`) and researcher publication records.
- Backup/restore scripts under `scripts/` and an nginx TLS example under
  `deploy/nginx/`.

## 2. Credentials and infrastructure you must supply (BLOCKED in local workspace)

| Area | Required values | Notes |
|---|---|---|
| Domain & TLS | Public DNS name, TLS certificate/key (e.g. Let's Encrypt) | Required for `https://` `FRONTEND_URL` and `CORS_ORIGINS` |
| Database | Strong `POSTGRES_PASSWORD` (≥ 20 chars, not a default), optionally managed PostgreSQL 16/18 with `pgvector` and TLS | Compose DB is private; for managed DB set `DATABASE_URL` directly on `backend` |
| Secrets | Random `JWT_SECRET` (≥ 32 chars, e.g. `openssl rand -hex 32`), unique `ADMIN_PASSWORD` / `ADMIN_EMAIL` | Never reuse dev values from `.env` |
| SMTP | `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM` (real domain), `SMTP_FROM_NAME`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS`/`SMTP_USE_SSL`, optional `SMTP_CA_FILE` | Verified sender domain with SPF/DKIM/DMARC; worker verifies TLS certificate + hostname |
| Email queue secret | `EMAIL_PAYLOAD_KEY` (recommended: random 32+ chars, e.g. `openssl rand -hex 32`) | Encrypts queued template contexts at rest; blank derives from `JWT_SECRET`. Keep stable while queued rows exist; worker and backend must share it |
| Email webhooks (optional) | `EMAIL_WEBHOOK_SECRET` (generic HMAC), `RESEND_WEBHOOK_SECRET=whsec_...` (Svix), or `MAILGUN_WEBHOOK_SIGNING_KEY`, plus public HTTPS URL `https://<domain>/api/v1/email/webhook/{generic|resend|mailgun}` | Enables `delivered`/`bounced`/`complained` status updates from your provider; no secret = endpoint returns 503 |
| Stripe Test Mode | `PAYMENT_PROVIDER=stripe`, `STRIPE_SECRET_KEY=sk_test_...`, `STRIPE_PUBLISHABLE_KEY=pk_test_...`, `STRIPE_WEBHOOK_SECRET=whsec_...`, `STRIPE_SUCCESS_URL`, `STRIPE_CANCEL_URL`, public webhook URL `https://<domain>/api/v1/payments/webhook/stripe` | Keep `PAYMENTS_LIVE_ENABLED=false` until explicitly approved. Confirm PKR support on your Stripe account. |
| Reverse proxy | nginx/Caddy/ALB terminating TLS, forwarding to `127.0.0.1:8100` (API) and `127.0.0.1:3100` (web) | Example: `deploy/nginx/skillbridge.conf`; set `TRUSTED_PROXY_IPS` |
| Optional AI | `LLM_ENABLED=true`, `LLM_MODEL`, and one route: OpenAI-compatible (`LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, optional `LLM_API_KEY`) or Google Gemini (`LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, official `google-genai` SDK); shared `LLM_TIMEOUT_SECONDS` | Forwarded by Compose to backend + email-worker; keys stay server-side only. Without these the app runs and labels deterministic fallback honestly |
| Monitoring | Log shipping, uptime check on `/api/v1/health`, disk/backup alerts | Not bundled |

Also required: replace the seeded demo accounts/data before real use
(`SEED_DEMO_DATA=false` is enforced in production; provision the admin through
your own controlled process) and configure firewall rules (only 80/443 public).

## 3. Pre-deployment steps

1. **Provision a fresh host** with Docker Engine + Compose plugin and a TLS
   reverse proxy. Do not copy the development `.env` or its database volume.
2. **Create the production env file** on the host only, readable by root
   (`chmod 600`). Start from `.env.example` and set at minimum:

   ```dotenv
   ENVIRONMENT=production
   POSTGRES_PASSWORD=<strong-random-password>
   JWT_SECRET=<openssl rand -hex 32>
   CORS_ORIGINS=https://skillbridge.example
   FRONTEND_URL=https://skillbridge.example
   NEXT_PUBLIC_API_URL=https://skillbridge.example/api/v1
   BACKEND_PORT=8100
   FRONTEND_PORT=3100
   SEED_DEMO_DATA=false
   EXPOSE_DEV_TOKENS=false
   PAYMENT_SANDBOX_ENABLED=false
   REQUIRE_2FA_PRIVILEGED=true
   PAYMENTS_LIVE_ENABLED=false
   TRUSTED_PROXY_IPS=<docker bridge gateway IP, e.g. 172.18.0.1>
   SMTP_HOST=<smtp provider host>
   SMTP_PORT=587
   SMTP_USER=<smtp user>
   SMTP_PASSWORD=<smtp password>
   SMTP_FROM=no-reply@skillbridge.example
   SMTP_FROM_NAME=SkillBridge AI
   SMTP_USE_TLS=true
   SMTP_USE_SSL=false
   SMTP_CA_FILE=
   SMTP_MAX_ATTEMPTS=2
   SMTP_FROM_NAME=SkillBridge AI
   EMAIL_PAYLOAD_KEY=<openssl rand -hex 32>
   EMAIL_MAX_ATTEMPTS=5
   EMAIL_RETRY_BASE_SECONDS=60
   EMAIL_RETRY_MAX_SECONDS=3600
   EMAIL_WORKER_POLL_SECONDS=2
   EMAIL_WORKER_BATCH_SIZE=20
   EMAIL_WORKER_LEASE_SECONDS=180
   EMAIL_WORKER_HEARTBEAT_FILE=/tmp/skillbridge-email-worker.heartbeat
   EMAIL_WEBHOOK_SECRET=<random 16+ chars, if using /webhook/generic>
   RESEND_WEBHOOK_SECRET=<whsec_..., if using /webhook/resend>
   MAILGUN_WEBHOOK_SIGNING_KEY=<if using /webhook/mailgun>
   EMAIL_WEBHOOK_TOLERANCE_SECONDS=300
   EMAIL_WEBHOOK_MAX_BODY_BYTES=65536
   PAYMENT_PROVIDER=stripe
   STRIPE_SECRET_KEY=sk_test_...
   STRIPE_PUBLISHABLE_KEY=pk_test_...
   STRIPE_WEBHOOK_SECRET=whsec_...
   STRIPE_SUCCESS_URL=https://skillbridge.example/dashboard/student?payment=success
   STRIPE_CANCEL_URL=https://skillbridge.example/courses?payment=cancelled
   STRIPE_CURRENCY=pkr
   ADMIN_EMAIL=admin@skillbridge.example
   ADMIN_PASSWORD=<strong-password>
   ```

   `NEXT_PUBLIC_API_URL` is baked into the frontend at **build time**; rebuild
   the frontend whenever it changes. CORS must list the exact HTTPS origin(s).
   This starts `email-worker` alongside `backend`/`frontend`; do not scale it
   to zero while queued mail exists.
3. **Build and start** with the production override:

   ```bash
   docker compose --env-file .env.production \
     -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   ```

   Do **not** include `docker-compose.override.yml` (development-only). Compose
   auto-loads `docker-compose.override.yml` when both files are in the working
   directory, so pass `--env-file` and run from a deployment directory that
   contains only the two compose files/source, or explicitly exclude it with
   `COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml`. Confirm
   `docker compose config` does not expose `db` or `redis` ports.
4. **Apply migrations** (also run automatically by the backend command):

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend alembic upgrade head
   docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend alembic current
   ```

   Before any future migration on existing data, take a backup first:
   `scripts/backup_db.sh`.
5. **Provision the admin**: the production entrypoint does not seed demo users.
   Check the seeding/CLI procedure in `SETUP_GUIDE.md`/`FINAL_README.md` or
   create the admin through your controlled provisioning process, then log in
   (2FA code arrives by email).
6. **Configure nginx** using `deploy/nginx/skillbridge.conf` (replace domain and
   certificate paths), reload nginx and verify HTTPS.

## 4. Post-deployment verification

- `curl -fsS https://skillbridge.example/api/v1/health` →
  `{"status":"ok","database":"ok","redis":"ok","environment":"production"}`.
- Invalid config refusal: temporarily run with `EXPOSE_DEV_TOKENS=true` (do not
  deploy) and confirm the API refuses to boot.
- Email worker: `docker compose ... ps email-worker` shows healthy and
  `docker compose ... logs --tail=50 email-worker` has no repeating errors.
  The worker shares the production `.env`, DB and `EMAIL_PAYLOAD_KEY` with
  `backend`; keep at least one worker running. It writes the heartbeat file
  every poll cycle (healthcheck fails if stale > 60s). For a one-shot check run
  `docker compose ... exec email-worker python -m app.worker --once`.
- Registration: register a real address, confirm the API returns
  `verification_email_queued: true` and `/admin/emails` advances
  `queued → sent` (then `delivered` if a webhook is configured), and the
  branded verification email arrives in a real inbox; verify, log in.
- Retry/delivery ledger: confirm SMTP failures show `retrying` with
  `next_attempt_at` and backoff, then terminal `failed` after
  `EMAIL_MAX_ATTEMPTS` (or immediately on permanent SMTP auth/5xx errors), with
  no token/link/OTP in `last_error`. Confirm successful rows clear encrypted
  payloads and record `sent_at`.
- Provider webhook (if configured): send a signed test event (or use the
  provider's test/delivery event) and confirm `delivered`/`bounced`/
  `complained`, duplicate deliveries return `duplicate: true`, and a bad
  signature/stale timestamp returns 400 (see `tests/test_email_delivery_hardening.py`
  for exact generic/Resend/Mailgun signature formats).
- Privileged login: teacher/admin receives a 6-digit OTP by email; wrong codes
  lock the challenge after 5 attempts.
- Password reset: request email, reset once, confirm old sessions are revoked.
- Sessions: `Settings → Active sessions` lists devices; revoke one, revoke all.
- Stripe **Test Mode** (only after keys/webhook are configured):
  - create a checkout session as a student, pay with Stripe test card
    `4242 4242 4242 4242`, confirm enrollment unlocks only after the signed
    `checkout.session.completed` webhook is processed;
  - inspect `Admin → Payments`, `Admin → Emails`, `Admin → Webhooks`;
  - trigger Stripe CLI test events (duplicate event, `charge.refunded`,
    `checkout.session.expired`) and confirm idempotent handling;
  - confirm the webhook endpoint rejects requests without a valid signature.
- Backups: run `scripts/backup_db.sh`, then a restore drill into a throwaway DB:

  ```bash
  scripts/restore_db.sh backups/db_<timestamp>.dump --yes --target-db skillbridge_restore_drill
  docker compose exec db psql -U "$POSTGRES_USER" -d skillbridge_restore_drill -c "select count(*) from users;"
  docker compose exec db dropdb -U "$POSTGRES_USER" skillbridge_restore_drill
  ```

## 5. Backups & restore

- **Backup**: `scripts/backup_db.sh [output.dump]` streams a custom-format
  `pg_dump` from the `db` service, validates the `PGDMP` header and writes
  atomically under `backups/`. Schedule it with cron, for example:

  ```cron
  15 2 * * * cd /opt/skillbridge && scripts/backup_db.sh >> /var/log/skillbridge-backup.log 2>&1
  ```

  Copy backups off-host (object storage) and define retention (e.g. 14 daily +
  8 weekly). Also snapshot the `storage_data` volume (uploaded files).
- **Restore**: `scripts/restore_db.sh <backup.dump> --yes [--target-db NAME]`.
  Without `--target-db` it backs up the current database first, stops
  backend/frontend, replaces the `public` schema and restores in a single
  transaction, then restarts the app. On any failure the transaction rolls back
  and services are restarted. Use `--target-db` for drills.
- **Migration rollback**: restore the pre-migration backup (preferred), or for
  a reversible migration run `alembic downgrade <revision>` inside `backend`
  after taking a fresh backup. The hardening migration
  (`a1b2c3d4e5f6`) has a full downgrade that only drops objects it created;
  the email queue/webhook migration (`b2c3d4e5f6a7`, current head) adds the
  queue/lease/correlation/webhook-timestamp columns and indexes with a full
  downgrade. Before downgrading `b2c3d4e5f6a7`, drain pending queued emails
  (stop the worker and let `queued`/`retrying`/`processing` rows finish or
  expire) because downgrade drops the encrypted payload and queue columns.

## 6. Live payments (explicit approval required)

`PAYMENTS_LIVE_ENABLED=false` is enforced in `docker-compose.prod.yml` and live
keys are refused unless all merchant keys for the chosen provider are present
and non-sandbox. Do **not** enable live payments, swap in `sk_live_...` keys, or
collect real money until:

1. Stripe Test Mode end-to-end (checkout, webhooks, refunds, failures) is
   verified with the operator's own test account;
2. currency/merchant eligibility is confirmed;
3. finance/refund/support procedures are agreed;
4. the platform owner explicitly approves live mode and sets
   `PAYMENTS_LIVE_ENABLED=true` plus live keys in the production env file.

## 7. Known gaps that remain operator work

- Real SMTP inbox delivery, real provider delivery/bounce webhooks, real
  Stripe Test Mode checkout/webhooks, and public HTTPS deployment are **not
  verified** in this workspace (no credentials or public domain were
  provided). Automated tests use a local SMTP capture server, mocked SMTP
  delivery and httpx mock transport; the async worker/webhook paths are
  verified against SQLite and signed test requests, not a live provider.
- Optional real LLM/embeddings need provider credentials; without them the
  fallback is clearly labelled.
- No malware scanning / object storage for uploads, no CAPTCHA/edge WAF, no
  centralized alerting. Add these according to your risk assessment.
- Browser access tokens are stored in browser storage (httpOnly cookies are also
  set by the API); evaluate stricter cookie-only handling during a security
  review.
