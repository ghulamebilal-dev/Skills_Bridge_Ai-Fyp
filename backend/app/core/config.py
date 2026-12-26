from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SkillBridge AI API"
    environment: str = "development"
    # Sentry error monitoring. Blank DSN disables reporting (local/tests).
    sentry_dsn: str = ""
    sentry_environment: str = ""
    sentry_release: str = ""
    database_url: str = "postgresql+psycopg://skillbridge:skillbridge@db:5432/skillbridge"
    redis_url: str = "redis://redis:6379/0"
    jwt_secret: str = "change-me-in-production-use-a-long-random-secret"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    cors_origins: str = "http://localhost:3000"
    frontend_url: str = "http://localhost:3000"
    # Comma-separated exact IPs/CIDRs of reverse proxies allowed to supply
    # X-Forwarded-For (e.g. "172.18.0.1" or "172.16.0.0/12"). Empty = ignore
    # forwarded headers and use the direct socket peer.
    trusted_proxy_ips: str = ""
    storage_dir: str = "/data/storage"
    max_upload_mb: int = 10
    # When true (local development only) verification/reset tokens are returned
    # in API responses so flows can be exercised without an SMTP server.
    expose_dev_tokens: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@skillbridge.example"
    smtp_from_name: str = "SkillBridge AI"
    smtp_use_tls: bool = True   # STARTTLS on submission port 587
    smtp_use_ssl: bool = False  # implicit TLS (usually port 465)
    smtp_timeout_seconds: float = 15.0
    smtp_max_attempts: int = 2
    # Optional PEM CA bundle used to verify the SMTP server certificate.
    # Blank = system trust store via ssl.create_default_context().
    smtp_ca_file: str = ""
    # Durable email queue / worker. Queue payloads (which contain action links
    # and OTP codes) are encrypted at rest with EMAIL_PAYLOAD_KEY (or a key
    # derived from JWT_SECRET when blank) and cleared on terminal states.
    email_payload_key: str = ""
    email_max_attempts: int = 5
    email_retry_base_seconds: int = 60
    email_retry_max_seconds: int = 3600
    email_worker_poll_seconds: float = 2.0
    email_worker_batch_size: int = 20
    email_worker_lease_seconds: int = 180
    email_worker_heartbeat_file: str = "/tmp/skillbridge-email-worker.heartbeat"
    # Email provider webhook verification (delivered / bounced / complained).
    # generic: HMAC-SHA256 header "X-SkillBridge-Signature: t=<unix>,v1=<hex>"
    # resend: Svix signature headers + whsec_... secret
    # mailgun: body signature {timestamp, token, signature}
    email_webhook_secret: str = ""
    resend_webhook_secret: str = ""
    mailgun_webhook_signing_key: str = ""
    email_webhook_tolerance_seconds: int = 300
    email_webhook_max_body_bytes: int = 65536
    # Privileged roles (teacher/psychologist/researcher/admin) must pass an
    # emailed one-time code after password login. Cannot be disabled in prod.
    require_2fa_privileged: bool = True
    admin_email: str = ""
    admin_password: str = ""
    admin_name: str = "Platform Admin"
    # Phase 2
    webrtc_stun_urls: str = "stun:stun.l.google.com:19302"
    webrtc_turn_url: str = ""
    webrtc_turn_username: str = ""
    webrtc_turn_credential: str = ""
    sfu_provider: str = ""  # e.g. livekit/mediasoup endpoint for large sessions (Phase 3+)
    # Blueprint v2 App. C: LiveKit SFU + coturn TURN (server-side only).
    livekit_url: str = ""        # e.g. wss://livekit.example.com
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    turn_url: str = ""           # e.g. turn:turn.example.com:3478
    turn_secret: str = ""        # coturn static-auth-secret (time-limited creds)
    turn_username: str = ""
    turn_credential: str = ""
    sfu_url: str = ""
    sfu_api_key: str = ""
    sfu_api_secret: str = ""
    crisis_contacts: str = ("Rescue 1122; Edhi Foundation 115; "
                            "contact your local emergency services or a trusted person nearby")
    payment_sandbox_enabled: bool = True
    # Phase 06 LMS. COURSE_MODERATION_ENABLED=false (default): a verified
    # teacher's publish goes straight to published. true: publish ->
    # pending_approval, admin approve/reject (with reason) decides.
    course_moderation_enabled: bool = False
    lms_max_upload_mb: int = 25
    # Env meeting provider (Zoom/Meet/Teams API) — stub adapter: with no
    # provider/key configured the API reports not_configured and refuses to
    # create env_api meetings; external-link meetings always work.
    live_meeting_provider: str = ""       # e.g. "zoom"; blank = not configured
    live_meeting_api_base_url: str = ""
    live_meeting_api_key: str = ""
    rate_limit_per_minute: int = 60
    # Phase 3 — AI. All optional: with no provider configured the assistant
    # runs in a clearly labelled deterministic fallback mode and no model
    # is presented as trained/deployed. Never put real keys in .env.example.
    ai_llm_provider: str = ""  # e.g. "openai_compatible"; blank = not configured
    ai_llm_base_url: str = ""  # e.g. https://api.openai.com/v1
    ai_llm_api_key: str = ""
    ai_llm_model: str = ""
    ai_llm_timeout_seconds: float = 30.0
    ai_embedding_provider: str = "hashing"  # hashing | sentence_transformers
    ai_embedding_model: str = ""  # sentence-transformers model name when used
    ai_embedding_dimension: int = 384
    ai_rag_top_k: int = 5
    ai_rate_limit_per_minute: int = 30
    ai_max_document_mb: int = 10
    ai_tool_timeout_seconds: float = 10.0
    # Baseline hybrid recommendation weights (transparent, tunable).
    ai_rec_weight_subject: float = 3.0
    ai_rec_weight_level: float = 2.0
    ai_rec_weight_budget: float = 1.5
    ai_rec_weight_language: float = 1.0
    ai_rec_weight_rating: float = 2.0
    ai_rec_weight_trial: float = 0.5
    ai_rec_weight_experience: float = 1.0
    # Phase 04 hybrid recommendation weights (env PHASE04_WEIGHT_*; the
    # ranker normalizes them, and the collaborative share is scaled by
    # signal density with the remainder redistributed to content).
    phase04_weight_content: float = 0.30
    phase04_weight_collaborative: float = 0.15
    phase04_weight_skill_gap: float = 0.20
    phase04_weight_goal: float = 0.15
    phase04_weight_budget: float = 0.10
    phase04_weight_availability: float = 0.10
    phase04_budget_hard_exclude_multiplier: float = 3.0
    # --- Blueprint v2: REAL external providers (user override of the PDF
    # sandbox-only rule R-15). Defaults are TEST mode. Live money moves only
    # when payments_live_enabled=true AND the operator supplies their own
    # live keys in .env; validation below refuses every mismatch. Keys are
    # server-side only: never in git, .env.example, logs, or API responses.
    # LLM. LLM_* is primary; AI_LLM_* above is a legacy fallback read by the
    # provider when LLM_* is blank. LLM_PROVIDER selects the adapter:
    # "openai_compatible" (generic /chat/completions via LLM_BASE_URL) or
    # "gemini" (official Google Gen AI SDK). LLM_MODEL and
    # LLM_TIMEOUT_SECONDS are shared; Gemini reads GEMINI_API_KEY.
    llm_enabled: bool = True
    llm_provider: str = ""       # openai_compatible | gemini; blank = fallback
    llm_base_url: str = ""       # e.g. https://api.openai.com/v1 (OpenAI-compatible only)
    llm_api_key: str = ""        # OpenAI-compatible endpoint key
    llm_model: str = ""          # model ID for the selected provider
    llm_timeout_seconds: float = 30.0
    # Google Gemini (official google-genai SDK). Used only when
    # LLM_PROVIDER=gemini (or legacy AI_LLM_PROVIDER=gemini); blank = provider
    # is reported not configured and callers use the labelled fallback.
    gemini_api_key: str = ""
    # Phase 07 embedding API (OpenAI-compatible /embeddings). Blank provider
    # = labelled lexical hashing fallback, never presented as semantic.
    embedding_provider: str = ""   # e.g. "openai_compatible"; blank = fallback
    embedding_base_url: str = ""   # e.g. https://api.openai.com/v1
    embedding_api_key: str = ""
    embedding_model: str = ""
    embedding_timeout_seconds: float = 30.0
    # Phase 07 per-user daily AI request quota default (admin-editable in
    # ai_config; this env value seeds the singleton on first use).
    phase07_daily_quota: int = 50
    phase07_practice_xp_daily_cap: int = 50
    # Payments. payment_provider: sandbox | stripe | easypaisa | jazzcash
    payment_provider: str = "sandbox"
    payments_live_enabled: bool = False
    stripe_secret_key: str = ""        # sk_test_... / sk_live_... (own key)
    stripe_publishable_key: str = ""   # pk_test_... / pk_live_...
    stripe_webhook_secret: str = ""    # whsec_...
    stripe_success_url: str = ""       # hosted-checkout return URLs
    stripe_cancel_url: str = ""
    stripe_currency: str = "pkr"
    easypaisa_merchant_id: str = ""
    easypaisa_store_id: str = ""
    easypaisa_api_key: str = ""        # merchant hash/HMAC key
    easypaisa_api_base_url: str = ""   # sandbox or production hosted page/API
    easypaisa_return_url: str = ""
    jazzcash_merchant_id: str = ""
    jazzcash_password: str = ""
    jazzcash_integrity_salt: str = ""
    jazzcash_api_base_url: str = ""
    jazzcash_return_url: str = ""
    # ML artifact (optional): "real" loads a joblib artifact from
    # ml_model_path. No fake/placeholder model is bundled any more.
    ml_model_provider: str = "none"    # none | real
    ml_model_path: str = ""            # e.g. ./models/model.joblib

    @property
    def payments_mode(self) -> str:
        return "live" if self.payments_live_enabled else "test"

    @model_validator(mode="after")
    def _validate_real_providers(self):
        self.environment = self.environment.strip().lower()
        live = self.payments_live_enabled
        provider = (self.payment_provider or "sandbox").strip().lower()
        if provider not in ("sandbox", "stripe", "easypaisa", "jazzcash"):
            raise ValueError("PAYMENT_PROVIDER must be sandbox, stripe, "
                             "easypaisa or jazzcash")
        self.payment_provider = provider
        # Stripe key/mode match: a live key without the explicit live flag
        # (and a test key with it) is a startup-refusing mismatch.
        for name, value, test_p, live_p in (
                ("STRIPE_SECRET_KEY", self.stripe_secret_key, "sk_test_", "sk_live_"),
                ("STRIPE_PUBLISHABLE_KEY", self.stripe_publishable_key, "pk_test_", "pk_live_")):
            v = (value or "").strip()
            if not v:
                continue
            if v.startswith(live_p) and not live:
                raise ValueError(
                    f"{name} is a LIVE key but PAYMENTS_LIVE_ENABLED is not "
                    "true; refusing to start (set the flag deliberately, "
                    "with your own keys, to enable live payments)")
            if v.startswith(test_p) and live:
                raise ValueError(
                    f"{name} is a TEST key but PAYMENTS_LIVE_ENABLED=true; "
                    "refusing to start in mismatched mode")
            if not v.startswith((test_p, live_p, "rk_test_", "rk_live_")):
                raise ValueError(f"{name} does not look like a Stripe key")
            if v.startswith("rk_live_") and not live:
                raise ValueError(f"{name} is a LIVE key but "
                                 "PAYMENTS_LIVE_ENABLED is not true")
            if v.startswith("rk_test_") and live:
                raise ValueError(f"{name} is a TEST key but "
                                 "PAYMENTS_LIVE_ENABLED=true")
        if self.stripe_webhook_secret and not \
                self.stripe_webhook_secret.strip().startswith("whsec_"):
            raise ValueError("STRIPE_WEBHOOK_SECRET must start with whsec_")
        if live:
            if provider == "sandbox":
                raise ValueError("PAYMENTS_LIVE_ENABLED=true with "
                                 "PAYMENT_PROVIDER=sandbox is contradictory; "
                                 "choose a real provider")
            configured = {
                "stripe": bool(self.stripe_secret_key.strip()
                               and self.stripe_webhook_secret.strip()),
                "easypaisa": bool(self.easypaisa_merchant_id.strip()
                                  and self.easypaisa_api_key.strip()
                                  and self.easypaisa_api_base_url.strip()),
                "jazzcash": bool(self.jazzcash_merchant_id.strip()
                                 and self.jazzcash_integrity_salt.strip()
                                 and self.jazzcash_api_base_url.strip()),
            }
            if not configured[provider]:
                raise ValueError(
                    f"PAYMENTS_LIVE_ENABLED=true but {provider} merchant "
                    "keys are incomplete in .env; refusing live mode "
                    "without the operator's own keys")
            wallet_url = {"easypaisa": self.easypaisa_api_base_url,
                          "jazzcash": self.jazzcash_api_base_url}.get(provider, "")
            if "sandbox" in wallet_url.lower():
                raise ValueError("PAYMENTS_LIVE_ENABLED=true but the wallet "
                                 "API base URL still points at a sandbox")
        if self.llm_enabled and self.llm_provider.strip() and \
                not (self.llm_model.strip() or self.ai_llm_model.strip()):
            raise ValueError("LLM_PROVIDER is set but LLM_MODEL is blank")
        # Optional SMTP/TLS and queue/webhook bounds. Invalid values fail
        # closed at startup instead of surfacing as worker crashes.
        if self.email_payload_key.strip() and len(self.email_payload_key.strip()) < 32:
            raise ValueError("EMAIL_PAYLOAD_KEY must be at least 32 characters when set")
        if self.email_max_attempts < 1 or self.email_max_attempts > 20:
            raise ValueError("EMAIL_MAX_ATTEMPTS must be between 1 and 20")
        if self.email_retry_base_seconds < 1:
            raise ValueError("EMAIL_RETRY_BASE_SECONDS must be at least 1")
        if self.email_retry_max_seconds < self.email_retry_base_seconds:
            raise ValueError("EMAIL_RETRY_MAX_SECONDS must be >= EMAIL_RETRY_BASE_SECONDS")
        if self.email_worker_poll_seconds <= 0:
            raise ValueError("EMAIL_WORKER_POLL_SECONDS must be positive")
        if self.email_worker_batch_size < 1:
            raise ValueError("EMAIL_WORKER_BATCH_SIZE must be at least 1")
        if self.email_worker_lease_seconds < 1:
            raise ValueError("EMAIL_WORKER_LEASE_SECONDS must be at least 1")
        if self.email_webhook_tolerance_seconds < 1:
            raise ValueError("EMAIL_WEBHOOK_TOLERANCE_SECONDS must be at least 1")
        if self.email_webhook_max_body_bytes < 256:
            raise ValueError("EMAIL_WEBHOOK_MAX_BODY_BYTES must be at least 256")
        if self.email_webhook_secret.strip() and len(self.email_webhook_secret.strip()) < 16:
            raise ValueError("EMAIL_WEBHOOK_SECRET must be at least 16 characters")
        if self.resend_webhook_secret.strip() and not \
                self.resend_webhook_secret.strip().startswith("whsec_"):
            raise ValueError("RESEND_WEBHOOK_SECRET must start with whsec_")
        if self.smtp_port < 1 or self.smtp_port > 65535:
            raise ValueError("SMTP_PORT must be between 1 and 65535")
        if self.environment == "production":
            if self.expose_dev_tokens:
                raise ValueError("EXPOSE_DEV_TOKENS must be false in production")
            if not self.require_2fa_privileged:
                raise ValueError("REQUIRE_2FA_PRIVILEGED must be true in production")
            if self.payment_sandbox_enabled:
                raise ValueError("PAYMENT_SANDBOX_ENABLED must be false in production")
            if len(self.jwt_secret.strip()) < 32 or "change-me" in self.jwt_secret.lower():
                raise ValueError("Production JWT_SECRET must be a non-placeholder secret of at least 32 characters")
            try:
                database_url = make_url(self.database_url)
            except Exception as exc:
                raise ValueError("Production DATABASE_URL is invalid") from exc
            if database_url.get_backend_name() != "postgresql" or \
                    not database_url.username or not database_url.password or \
                    len(database_url.password) < 20 or \
                    database_url.password.lower() in {
                        "skillbridge", "skillbridge_dev_password", "change-me"}:
                raise ValueError("Production DATABASE_URL must use PostgreSQL and a non-default password of at least 20 characters")
            frontend = urlsplit(self.frontend_url)
            if frontend.scheme != "https" or not frontend.netloc:
                raise ValueError("Production FRONTEND_URL must use HTTPS")
            origins = self.cors_origin_list
            if not origins or any(urlsplit(origin).scheme != "https"
                                  or not urlsplit(origin).netloc for origin in origins):
                raise ValueError("Production CORS_ORIGINS must contain HTTPS origins only")
            if not self.smtp_host.strip() or not self.smtp_from.strip() or \
                    self.smtp_from.lower().endswith(".example") or \
                    not (self.smtp_use_tls or self.smtp_use_ssl):
                raise ValueError("Production requires a real SMTP host/sender and TLS")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def dev_tokens_enabled(settings: Settings | None = None) -> bool:
    """Development-only token exposure. Production is always denied, even if
    a Settings object was mutated after validation."""
    s = settings or get_settings()
    return bool(s.expose_dev_tokens and s.environment.strip().lower() != "production")
