# Known limitations (Phases 1–3)

- **Payments are sandbox-only.** Checkout/pay/refund simulate transactions;
  no real gateway, escrow, payouts, or card data. Teacher "earnings" are
  sandbox aggregates.
- **No genuinely trained AI/ML model (Phase 3).** The registry seed rows
  (`performance_prediction`, `recommender`, `irt_adaptive`, `wellbeing_risk`)
  are `NOT_CONFIGURED` placeholders with no metrics. Recommendations are
  transparent weighted rules, learning paths are baseline rules, and
  performance prediction returns `NOT_TRAINED`/`prediction: null` until a
  model trained on a real registered dataset is approved and deployed.
  Synthetic smoke models exist only to verify the pipeline and can never be
  approved/deployed. No wellbeing risk model or risk score exists.
- **No LLM credentials bundled.** Without a configured provider — either
  OpenAI-compatible (`LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`,
  optional `LLM_API_KEY`, `LLM_MODEL`) or Google Gemini
  (`LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, `LLM_MODEL`, official
  `google-genai` SDK), with `LLM_ENABLED=true`; legacy `AI_LLM_*` names
  remain a per-field fallback — the assistant and teacher drafting run in a
  labelled deterministic fallback (keyword intents, template answers — not
  a language model). Both adapters are covered by mocked tests (HTTP and
  official SDK shapes); no live provider has been exercised in the build
  VM.
- **Default embeddings are not semantic.** The hashing embedder is a lexical
  baseline (signed unigram/bigram hashing); hybrid retrieval leans on BM25.
  SentenceTransformers, LangGraph and scikit-learn are optional extras in
  `backend/requirements-ai.txt`, **not installed** in the base image; the
  SentenceTransformers adapter reports unavailable and retrieval degrades to
  labelled BM25-only rather than faking transformer embeddings.
- **Retrieval is in-memory and capped.** Search loads up to 5,000 chunks of
  visible READY documents and scores BM25 + cosine in process; documents are
  capped at 2,000 chunks. The migration creates a pgvector
  `embedding_vector vector(384)` column + HNSW index on PostgreSQL, but it is
  unmapped, unbackfilled, unused by retrieval, and its DDL is **unrun**
  (no PostgreSQL in the build VM). Changing `AI_EMBEDDING_DIMENSION` away
  from 384 needs a follow-up migration. Ingestion and training are
  synchronous in-request (no background queue); PDF extraction has no OCR,
  so scanned-image PDFs fail with an honest error.
- **Adaptive IRT is uncalibrated.** 1PL/2PL maths, EAP theta and
  max-information selection are implemented, but item parameters are
  difficulty-mapped (EASY −1 / MEDIUM 0 / HARD 1, a = 1) because questions
  have no calibrated parameters; theta is a practice estimate, not a
  measurement. The Rasch calibration utility is offline-only (no endpoint,
  never auto-run) and needs a real response matrix with ≥20 responses/item
  for stable parameters.
- **Assistant scope is deliberately narrow.** Read/draft tools only — it
  cannot book, enrol, pay, or change grades/XP; intent classification is
  deterministic keyword matching (English/Urdu/Roman Urdu), so unusual
  phrasing may route to the general/document answer. Execution monitoring
  stores redacted summaries only; there is no drift/quality dashboard beyond
  admin overview counts and feedback tallies.
- **Virtual classroom is peer-to-peer WebRTC.** Without a TURN server
  (`WEBRTC_TURN_*`), strict NAT/firewalls may block media; the UI labels
  this. Large group sessions need an SFU (`SFU_PROVIDER` boundary only).
  Signaling is in-process; multi-replica needs Redis pub/sub.
- **Email delivery needs SMTP configuration and the email worker.** Without
  SMTP, messages are never sent or queued; the delivery row is recorded
  `failed` with `SMTP not configured` and the API reports sent/queued false.
  With SMTP configured, auth/notification/receipt emails are queued in the
  encrypted-at-rest `email_deliveries` ledger and require the `email-worker`
  service (`python -m app.worker`, included in Docker Compose) to deliver and
  retry with exponential backoff; without a running worker they stay `queued`.
  Outbound SMTP verifies TLS certificates/hostnames via
  `ssl.create_default_context()`. Delivered/bounced/complained status updates
  need a configured signed provider webhook (`POST
  /api/v1/email/webhook/{generic|resend|mailgun}`); plain SMTP alone cannot
  report inbox delivery. Real external SMTP/provider delivery has not been
  verified in this workspace (no provider credentials/public webhook URL).
  Notifications remain available in-app regardless.
- **Redis is provisioned and health-checked**; current logic (including the
  in-app rate limiter and signaling hub) works without it and degrades
  honestly. Transactional email is queued in PostgreSQL and delivered by the
  standalone `email-worker` process; other background jobs/reminder scheduling
  are not yet queued.
- **File storage is local-volume based** behind a storage abstraction.
  Swap in S3/MinIO for multi-instance deployments.
- **Wellbeing retention automation** is a deployment/institutional-policy
  task; access control and consent are enforced in code (see
  docs/WELLBEING_PRIVACY.md). Crisis contacts must be verified per region.
- **Access tokens in localStorage** (plus httpOnly cookies) — review against
  your threat model before commercial launch.
- Availability is weekly recurring windows only (no date-specific exceptions
  or group capacity enforcement). Assessment reminders are notification-ready
  but not scheduled.
- No CAPTCHA or malware scanning on uploads; extension + content-type agreement, size cap, PDF magic bytes and binary-text rejection validated.
  Rate limiting covers sensitive Phase 2 endpoints (in-app limiter).
- Legal pages are project-appropriate drafts, not counsel-reviewed.
