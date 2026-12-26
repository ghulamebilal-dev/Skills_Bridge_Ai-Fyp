# API reference (base: `/api/v1`)

Interactive OpenAPI docs are served at `/docs` by FastAPI. Auth is
`Authorization: Bearer <access_token>` (httpOnly cookies are also set).

## Auth & identity
| Method | Path | Who | Notes |
|---|---|---|---|
| POST | `/auth/register` | public | role STUDENT/TEACHER/PSYCHOLOGIST; ADMIN → 403; returns `verification_email_sent` + `verification_email_queued` |
| POST | `/auth/login` | public | returns access + refresh tokens (privileged roles receive emailed OTP challenge) |
| POST | `/auth/refresh` | public | rotates refresh token |
| POST | `/auth/logout` | any | revokes refresh token |
| POST | `/auth/forgot-password` / `/auth/reset-password` | public | single-use expiring token; forgot returns `email_sent` + `email_queued` |
| POST | `/auth/verify-email` / `/auth/resend-verification` | public | resend returns `email_sent` + `email_queued` |
| GET/PATCH | `/auth/me` | any | PATCH has no role field by design |
| PUT | `/auth/me/student-profile` | student | |
| POST | `/auth/me/avatar` | any | image upload, validated |

## Marketplace (public; only VERIFIED teachers + APPROVED listings)
| GET | `/marketplace/teachers?q&subject&level&min_price&max_price&min_rating&min_experience&mode&trial_available&has_availability&sort&page&page_size` |
| GET | `/marketplace/teachers/{id}` | detail + services + availability + reviews |
| GET | `/marketplace/services?q&kind&level&max_price` |
| GET | `/marketplace/meta` | subjects, levels, skills |
| POST/DELETE/GET | `/marketplace/favourites[/{teacher_id}]` | student |

Sorts: `rating`, `price_asc`, `price_desc`, `experience`, `newest`.

## Teacher (own resources)
`GET/PUT /teachers/me`, `POST /teachers/me/submit-for-verification`,
`POST/DELETE /teachers/me/credentials[/{id}]` (private),
`POST/PUT/DELETE /teachers/me/services[/{id}]` (edits return to PENDING_REVIEW),
`POST/DELETE /teachers/me/availability[/{id}]`.

## Trials & bookings (identity from token only)
| POST | `/bookings/trials` | student | 3-teacher cap, duplicate, availability, conflicts |
| POST | `/bookings` | student | approved service of verified teacher only |
| POST | `/bookings/trials/{id}/decision`, `/bookings/{id}/decision` | owner/teacher/admin | confirm/reject/cancel/complete per state machine |
| GET | `/bookings/mine` | student/teacher | includes trial usage |
| POST | `/bookings/{id}/review` | student | completed bookings only, one per booking |

## Admin (ADMIN only; actions audit-logged)
`GET /admin/stats`, `GET /admin/users?role&q`, `POST /admin/users/{id}/status`
(suspend/activate/disable), `GET /admin/verification-queue`,
`POST /admin/teachers/{id}/verification` (verify/reject/suspend/under_review),
`GET /admin/credentials/{id}/download`, `POST /admin/credentials/{id}/decision`,
`GET /admin/listings?status`, `POST /admin/listings/{id}/decision`,
`GET /admin/bookings`, `GET /admin/reports`, `POST /admin/reports/{id}/decision`,
`GET /admin/audit-logs`, `GET /admin/contact-messages`,
`POST /admin/contact-messages/{id}/handled`, `GET /admin/notifications`.

## Misc
`GET /health`, `GET /ai/status` (Phase 3 status — see below),
`GET/POST /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all`,
`POST /reports`, `POST /contact`, `GET /files/public/{key}` (avatars only).

## Transactional email delivery & provider webhooks
- Emails are queued asynchronously (`queued → processing → sent` or
  `retrying → failed`; attempts use exponential backoff and expired worker
  leases are recovered). First-request responses report `*_email_queued:
  true` and `*_email_sent: false`; `*_email_sent: true` means an idempotent
  duplicate was already accepted by SMTP. No SMTP configured = honest
  `failed` row with `SMTP not configured` and no payload stored.
- `GET /admin/email-deliveries?status&template&page&page_size` (ADMIN):
  statuses `queued|processing|retrying|sent|failed|delivered|bounced|complained`;
  returns attempts/max_attempts, timestamps, sanitized `last_error`,
  `message_id`/`provider_message_id`, and per-status summary counts. Never
  returns bodies, tokens or encrypted payloads.
- `POST /email/webhook/{provider}` (public, signature-required, raw-body
  verified before parsing; providers `generic`, `resend`, `mailgun`):
  updates the matching `sent` delivery to `delivered`, `bounced` or
  `complained`; deduplicated in `webhook_events`. Events outside
  `EMAIL_WEBHOOK_TOLERANCE_SECONDS`, bodies above
  `EMAIL_WEBHOOK_MAX_BODY_BYTES`, bad signatures, or unconfigured provider
  secrets are rejected (400/413/503).
  - `generic`: header `X-SkillBridge-Signature: t=<unix>,v1=<hex>` where the
    HMAC-SHA256 over `"<t>." + raw_body` uses `EMAIL_WEBHOOK_SECRET`.
  - `resend`: Svix headers `svix-id`, `svix-timestamp`, `svix-signature`
    with `RESEND_WEBHOOK_SECRET=whsec_...`.
  - `mailgun`: body `signature` object `{timestamp, token, signature}` HMAC
    with `MAILGUN_WEBHOOK_SIGNING_KEY`.
- `GET /admin/webhook-events?event_type&page&page_size` (ADMIN): provider
  webhook dedupe/processing ledger.
- Worker process: `python -m app.worker` (loop) or `python -m app.worker
  --once` (single batch). Docker Compose provides the `email-worker` service
  with a heartbeat-file healthcheck.

## Phase 2 — learning ecosystem
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/students/me/dashboard` | student | profile, goals, bookings, trials, courses, assessments, XP, recommendations |
| PUT | `/students/me/preferences` | student | level, interests, language, budget, availability, leaderboard opt-in, calm mode |
| GET/POST/PATCH/DELETE | `/students/me/goals[/{id}]` | student | learning goals CRUD |
| GET | `/students/me/adaptive` | student | topic/difficulty performance, knowledge gaps, IRT status (baseline, labelled) |
| GET | `/students/me/learning-path` | student | baseline steps with reasons |
| GET | `/students/me/assessments` | student | attempt history + summary |
| GET | `/courses?q&level&subject&max_price` | public | approved courses of verified teachers |
| GET | `/courses/mine` | student/teacher | enrolled / owned courses |
| GET | `/courses/{id}` | public/owner/enrolled | modules+lessons; content gated by enrollment/preview |
| POST | `/courses/{id}/publish` `/unpublish` | owner teacher | submit for admin review / draft |
| POST/DELETE | `/courses/{id}/modules[/{module_id}]` | owner | content management |
| POST/DELETE | `/courses/{id}/modules/{m}/lessons`, `/courses/{id}/lessons/{l}` | owner | |
| POST | `/courses/{id}/lessons/{l}/materials` | owner | private upload |
| GET | `/courses/materials/{id}/download` | owner/enrolled/admin | authenticated only |
| POST | `/courses/{id}/enroll` | student | unique enrollment |
| POST | `/courses/{id}/lessons/{l}/complete` | enrolled student | progress + XP (idempotent) |
| GET | `/courses/{id}/students` | owner/admin | enrolment + progress |
| GET/POST | `/assessments` | public*/teacher/admin | *published only; course-linked = enrolled only |
| GET | `/assessments/{id}` | any auth | questions without correct answers (owner sees answers) |
| POST | `/assessments/{id}/questions` `/publish` | owner/admin | |
| POST | `/assessments/{id}/attempts` | student | eligibility + attempt caps + deadline |
| POST | `/assessments/attempts/{id}/submit` | student | full validation, scoring, XP, gaps |
| GET | `/gamification/me` | student | XP/level/streak/badges/challenges/goals |
| PUT | `/gamification/goals` | student | daily/weekly targets |
| GET | `/gamification/leaderboard` | student | opt-in only, calm-mode excluded |
| GET | `/teachers/me/dashboard` | teacher | completion, calendar, students, enrolments, earnings (sandbox) |
| GET | `/announcements` | any auth | audience-filtered |

## Phase 2 — research, wellbeing, classroom, payments, AI readiness
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/research/mentors?q&domain` | public | verified mentors only |
| PUT | `/research/mentors/me` | verified teacher | opt-in + domains |
| POST/GET | `/research/mentorships`, `/research/mentorships/mine` | student/mentor | |
| POST | `/research/mentorships/{id}/decision` | mentor/student | confirm/reject/cancel/complete |
| POST/GET | `/research/mentorships/{id}/sessions` | parties | schedule/list |
| POST | `/research/mentorships/{id}/sessions/{s}/complete` | parties | progress note + XP |
| GET/POST/PATCH | `/research/goals[/{id}]` | student | |
| POST/GET | `/research/projects`, `/research/projects/mine`, `/research/projects/{id}` | members | |
| POST | `/research/projects/{id}/members` `/documents` | owner/members | |
| GET | `/research/projects/{id}/documents/{d}/download` | members | |
| GET | `/wellbeing/psychologists` | public | verified only |
| GET/PUT | `/wellbeing/psychologists/me` | psychologist | profile |
| POST/DELETE | `/wellbeing/psychologists/me/availability[/{id}]` | psychologist | |
| POST/GET | `/wellbeing/consents`, `/wellbeing/consents/mine` | student | grant/revoke |
| GET | `/wellbeing/screening/instruments` | public | PHQ-9/GAD-7 wording + crisis contacts |
| POST | `/wellbeing/screening` | student | consent required; Q9>0 → safety guidance |
| GET | `/wellbeing/screening/mine` | student | own history only |
| GET | `/wellbeing/screening/students/{id}` | psychologist | only with share consent (audit-logged) |
| POST/GET | `/wellbeing/appointments`, `/wellbeing/appointments/mine` | student/psychologist | teachers/admins → 403 |
| POST | `/wellbeing/appointments/{id}/decision` | parties | |
| POST/GET | `/wellbeing/appointments/{id}/notes` | psychologist/student | private unless shared |
| POST/GET | `/classroom/sessions`, `/classroom/sessions/mine`, `/classroom/sessions/{id}` | participants | |
| POST | `/classroom/sessions/{id}/join` `/leave` `/end` | participants/host | ICE config + TURN limitation |
| WS | `/classroom/ws/{id}?token=…` | participants | WebRTC signaling relay |
| POST | `/payments/checkout` | student | sandbox, booking or course |
| POST | `/payments/{id}/sandbox-pay` `/refund` | payer/admin | simulation only |
| GET | `/payments/mine` | student/teacher | sandbox history |
| GET | `/admin/phase2-overview` | admin | counts; wellbeing aggregate-only |
| GET | `/admin/transactions` | admin | sandbox transactions |
| POST | `/admin/announcements` | admin | in-app notifications |
| POST | `/admin/assessments/{id}/unpublish`, `/admin/challenges/{id}/toggle` | admin | audit-logged |
| GET | `/ai/status`, `/ai/models` | public | honest: no trained models (Phase 3 table below) |
| POST | `/ai/features/refresh` | student | transparent feature snapshot |

## Phase 3 — AI (`/ai` prefix; exact paths from `app/modules/ai/router.py`)

Assistant = student + teacher (psychologist/admin denied); recommendations/
adaptive/prediction = student; teacher draft/insights = teacher; registry/
datasets/training/evaluation = admin. Documents: any authenticated user,
`PRIVATE` default, `SHARED` = any authenticated, `PUBLIC_SAMPLE` = admin
only; reads are own+shared+sample (404 otherwise). Chat, document
upload/search, teacher draft and training are rate-limited per bucket
(`AI_RATE_LIMIT_PER_MINUTE`, default 30). No endpoint books, enrols, pays or
changes grades/XP. See `docs/AI_ARCHITECTURE.md`, `docs/MODEL_REGISTRY.md`,
`docs/DATASET_AND_TRAINING.md`.

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/ai/status` | public | phase 3, `ai_configured`, provider/embedding status, model statuses, IRT uncalibrated, wellbeing `NOT_TRAINED`, recommendations `baseline_hybrid` |
| GET | `/ai/models` | public | models + version statuses/metrics (null until really trained); seed rows are `NOT_CONFIGURED` placeholders |
| POST | `/ai/features/refresh` | student | real own-data feature snapshot (`student_feature_records`) |
| GET | `/ai/wellbeing/status` | student/psychologist/admin | teacher → 403; `risk_score: null`, no risk model |
| POST | `/ai/assistant/chat` | student/teacher | `{message ≤4000, conversation_id?, language auto/en/ur}` → answer, `mode` (`llm`/`deterministic_fallback`), `provider_status`, `tools_used`, citations, suggested actions, disclaimer, `injection_flagged` |
| GET | `/ai/assistant/conversations` | student/teacher | own conversations, latest 50, with message counts |
| GET | `/ai/assistant/conversations/{conversation_id}` | owner | messages with citations/tools/own feedback; 404 if not own |
| POST | `/ai/assistant/messages/{message_id}/feedback` | owner | `{rating: 1 or -1, comment?}`; assistant messages only, one row per user/message |
| POST | `/ai/documents` | any auth | multipart PDF/TXT/MD ≤ `AI_MAX_DOCUMENT_MB`, `title?`, `visibility` (default `PRIVATE`); synchronous extract/chunk/embed → `READY`/`FAILED` + chunk count |
| GET | `/ai/documents` | any auth | visible documents (own+shared+sample), latest 100 |
| GET | `/ai/documents/{document_id}` | visible | 404 if not visible |
| DELETE | `/ai/documents/{document_id}` | owner/admin | deletes file + chunks (cascade); audit-logged; 404 otherwise |
| POST | `/ai/documents/search` | any auth | `{query ≤500, top_k? 1–20}` → hybrid BM25+embedding RRF results with citations, `mode`, `embedding_status` |
| GET | `/ai/recommendations/teachers?limit&subject&max_budget&level` | student | baseline hybrid, verified+active only, score breakdown + reasons |
| GET | `/ai/recommendations/courses?limit` | student | baseline hybrid, approved courses of verified teachers, excludes enrolled |
| POST | `/ai/adaptive/sessions` | student | `{assessment_id?, subject?, topic?, max_questions? 1–20}` → session + first question (no answer key), theta/theta_se, `calibrated: false` label |
| GET | `/ai/adaptive/sessions/{session_id}` | owner student | current question or completion summary (topic performance, gaps <60%) |
| POST | `/ai/adaptive/sessions/{session_id}/answer` | owner student | `{question_id (must be current), selected_option}` → next max-information question or summary; `last_correct` |
| GET | `/ai/performance/prediction` | student | `DEPLOYED` model → prediction + version; otherwise `NOT_TRAINED`, `prediction: null`, real `features_available` |
| POST | `/ai/teacher/draft` | teacher | `{kind: lesson_outline/course_description/quiz_questions/announcement, topic, level?, language?}` → LLM or template draft, labelled review-before-use |
| GET | `/ai/teacher/insights` | teacher | own course progress + assessment averages (aggregates only, never wellbeing data) |
| GET | `/ai/admin/overview` | admin | provider/embedding status, execution totals/errors/avg duration, models, datasets, feedback counts, wellbeing status |
| GET | `/ai/admin/executions?limit` | admin | execution records (intent/provider/model/mode/duration/tokens/tools; redacted) |
| GET | `/ai/admin/models` | admin | models with full version payloads (artifact, checksum, dataset, `is_synthetic`, config, `previous_version_id`) |
| POST | `/ai/admin/models` | admin | `{name, task, description?}` → model + `NOT_CONFIGURED` version; duplicate name → 409 |
| POST | `/ai/admin/models/{model_id}/versions` | admin | `{version}` → `REGISTERED` version; duplicate → 409 |
| PATCH | `/ai/admin/model-versions/{version_id}/status` | admin | `{status}` guarded lifecycle transition; illegal/synthetic-approve/deploy → 409 |
| GET | `/ai/admin/datasets` | admin | datasets with validation report, checksum, `is_synthetic` |
| POST | `/ai/admin/datasets` | admin | multipart CSV + `name`, `task?`, `source_type` (`REAL`/`SYNTHETIC_SMOKE`), `version?` → `REGISTERED`/`INVALID` + validation report |
| POST | `/ai/admin/train` | admin | `{dataset_id, algorithm: linear/ridge, alpha?}` → new `EVALUATED` version with holdout MAE/RMSE/R² + artifact |
| GET | `/ai/admin/evaluations` | admin | regression/retrieval/recommendation evaluations with metrics + `is_synthetic` |
| POST | `/ai/admin/evaluate/retrieval` | admin | `{queries: [{query, relevant_document_ids}], k}` → mean recall@k + MRR + per-query details |
| POST | `/ai/admin/evaluate/recommendations` | admin | `{ranked_ids, relevant_ids, k}` → precision@k + recall@k |
