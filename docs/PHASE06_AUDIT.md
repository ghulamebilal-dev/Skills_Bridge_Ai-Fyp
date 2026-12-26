# Phase 06 LMS — Backend Audit (before build)

Scope: backend only, in `skillbridge-ai-phase06-lms` (copied from Phase 05).
Frontend is a later step; the contract it must build against is
`docs/PHASE06_API.md`. No Phase 7 features (AI assistant/eval/content-gen,
mental-health, messaging) were touched.

## What already existed (audited)

### Courses are TeacherService listings — there is no separate Course entity
- `app/db/models.py`: `TeacherService` (kind `SERVICE|COURSE|WORKSHOP|SEMINAR`,
  title/description/subject/level_code/price_pkr/duration_minutes/mode,
  `ListingStatus` DRAFT/PENDING_REVIEW/APPROVED/REJECTED/ARCHIVED,
  moderation_note) + thin `Course` detail row (service_id, total_sessions,
  curriculum). Course creation today: `POST /teachers/me/services`
  (starts PENDING_REVIEW for every kind, verified or not).
- `app/db/models_phase2.py`: `CourseModule` (course_service_id, title,
  sort_order), `Lesson` (module_id, title, content, video_url,
  duration_minutes, sort_order, is_preview), `LessonMaterial` (lesson_id,
  private storage_key, filename/content_type/size), `Enrollment`
  (unique student+course, ACTIVE/COMPLETED/CANCELLED/PENDING_PAYMENT,
  completed_at, last_lesson_id), `LessonProgress` (unique student+lesson,
  completed/completed_at).
- `app/modules/learning/router.py` (legacy course API, no prefix):
  `GET /courses` (APPROVED + verified teacher only, q/level/subject/max_price),
  `GET /courses/mine`, `GET /courses/{id}` (curriculum; lesson content only
  owner/enrolled/admin/preview), `POST /courses/{id}/publish` (always
  PENDING_REVIEW — admin moderation is hard-wired), `unpublish` (-> DRAFT),
  module/lesson add+delete (editing APPROVED content forces re-review),
  material upload (PDF/image only via `DOCUMENT_TYPES`) + enrolled-only
  download, `POST /courses/{id}/enroll` (free instant; paid ->
  PENDING_PAYMENT), `POST .../lessons/{id}/complete` (XP once via
  idempotency key `lesson:{student}:{lesson}`, course auto-completes at
  100% lessons, XP key `course-complete:{enrollment}`),
  `GET /courses/{id}/students` (owner/admin, with progress).
  No course create/edit/delete/reorder endpoints, no categories, difficulty,
  objectives, prerequisites, thumbnail, language, or completion config.

### Assessments (quizzes) already exist, MCQ-only
- `Assessment` (created_by, optional course_service_id, subject_name required,
  duration_minutes, max_attempts, pass_percent, is_published, is_practice),
  `AssessmentQuestion` (options_json, correct_option_index, points),
  `AssessmentAttempt` (server started_at, deadline enforced on submit,
  score/percent/passed), `AssessmentResponse` (selected_option_index +
  is_correct, both NOT NULL). Legacy endpoints hide correct answers from
  students until attempts are exhausted; XP once per assessment.
- Gap for LMS quizzes: true/false + short-answer, per-question marks already
  exist (points), publish window, results-visibility setting, manual grading
  queue. Decision: **extend these tables** (question_type, correct_answer_text,
  explanation; attempt grading_status; response text_answer/awarded_points,
  selected/is_correct become nullable) instead of a parallel quiz system.
  LMS quizzes are course-scoped Assessments created via `/lms/.../quizzes`;
  legacy `/assessments` behaviour is unchanged for MCQ rows.

### XP / gamification (Phase 05) — single ledger, reused as-is
- `xp_events` append-only ledger, unique `idempotency_key`; service
  `app/modules/phase05/xp.py::award()` (config points from `xp_configs`,
  duplicate-safe, then `evaluate_all` = levels/badges/challenges/streak
  rewards/rewards) and legacy wrapper `app/core/phase2.py::award_xp()`
  (same ledger, records daily activity for meaningful actions).
  `record_daily_activity()` drives streaks. Existing actions include
  lesson_complete (20), course_enroll (10), course_complete (100).
- Phase 06 adds config keys only: `module_complete`, `assignment_evaluated`,
  `quiz_pass`. No second XP system, no XP-granting endpoint.

### Payments — sandbox flow already activates enrolments
- `app/modules/payments/router.py`: `POST /payments/checkout`
  {course_service_id} -> PENDING sandbox transaction (labelled SANDBOX),
  `POST /payments/{id}/sandbox-pay` {outcome} -> SUCCEEDED activates/creates
  the Enrollment + course_enroll XP + notifications; refund returns enrolment
  to PENDING_PAYMENT. Real providers (Stripe/Easypaisa/JazzCash) settle via
  webhooks into the same enrolment activation. Phase 06 reuses this verbatim:
  paid enrolment = PENDING_PAYMENT until sandbox/provider success. No new
  payment code, no fake "confirm" endpoint.

### Classroom (WebRTC) — experimental, left alone
- `app/modules/classroom/router.py`: booking/trial/course-linked
  `ClassroomSession` + participants, WebSocket signaling relay, STUN by
  default, TURN/SFU only if env-configured (`ice_config()` says so plainly).
  Joining inside the window sets `attended=True` (self-certifying) — that is
  exactly what Phase 06 attendance must NOT do, so live classes are a new
  model with teacher-marked attendance; join events are evidence only.
  The WebRTC classroom remains as-is, documented experimental P2P;
  TURN/SFU unconfigured by default.

### Other reused infrastructure
- Auth/RBAC: `app/core/deps.py` (`get_current_user`, `optional_user`,
  `require_roles`), roles STUDENT/TEACHER/ADMIN/PSYCHOLOGIST/RESEARCHER,
  `TeacherProfile.verification_status` (PENDING/UNDER_REVIEW/VERIFIED/
  REJECTED/SUSPENDED).
- `app/core/audit.py`: `audit()` -> `audit_logs`, `notify()` -> `notifications`
  (in-app; `GET /notifications` exists).
- `app/core/storage.py`: LocalStorage private/public buckets, traversal guard
  (`/`/`..` in key -> 404), `validate_upload` (content-type allowlist, size
  cap, magic bytes for jpg/png/pdf/webp). Phase 06 extends validation to
  ppt/pptx/doc/docx/txt/zip-free document set with its own checker; files stay
  in the private bucket, served only via authorized download endpoints.
- Rate limiting: `app/core/phase2.py::rate_limit(bucket, limit)` in-process
  sliding window keyed by user id/IP. Applied to discussion/report/quiz-submit/
  upload endpoints.
- `Announcement` (admin, audience_role) — extended with course_service_id +
  is_hidden for course announcements. `Report` (reporter, target_type/id,
  status) — reused for discussion/report moderation queue.
- `Review` is booking-based (booking_id NOT NULL, unique) — extended with
  nullable course_service_id so course rating comes only from real course
  reviews; otherwise `rating: null` (teacher rating_avg is a seeded/profile
  aggregate and is NOT presented as a course rating).
- Certificates: only event-registration codes (`models_v2`) and Phase 05
  reward Markdown certificates exist; no course certificate. New table.
  `reportlab` is **not** in backend requirements and not installed in the
  test venv, so certificate PDFs are generated by a small hand-written
  minimal-PDF writer (valid PDF 1.4, Helvetica, escaped text) — documented,
  no new dependency.
- Seed: `app/seed.py` idempotent `seed/seed_phase2/seed_phase3/seed_phase04/
  seed_phase05`, labelled demo accounts/courses (two APPROVED demo courses
  with modules/lessons). Phase 06 adds `seed_phase06` in the same mechanism.
  No `is_demo` flag existed on courses (only is_sample/is_demo on Phase 03/04
  catalog rows); Phase 06 adds `teacher_services.is_demo`.
- Migrations: single head `d5e6f7a8b9c0` (Phase 05). Phase 06 migration
  `e6f7a8b9c0d1` revises it. Tests run on SQLite via `Base.metadata.create_all`
  + seed in `tests/conftest.py`; `tests/test_migrations.py` runs alembic
  upgrade head / downgrade base on a fresh DB.
- Response style (Phase 04/05 + legacy): plain dicts, lists as
  `{"items": [...], "total": n}`, errors as `{"detail": "..."}` with
  400/401/403/404/409/413/415/429, ISO-8601 datetimes, UPPER_SNAKE enums in
  legacy payloads. Phase 06 keeps dict/`items` style; LMS enums are
  lower_snake strings documented in PHASE06_API.md, with the legacy
  `status` (ListingStatus) also returned on course objects for compatibility.

## Reused / extended (no duplicates)
| Area | Decision |
|---|---|
| Course | `TeacherService(kind=COURSE)` + `Course` row; new columns on teacher_services (category, difficulty, objectives, prerequisites, thumbnail, language, total duration, is_demo, published_at); `ListingStatus` gains `SUSPENDED`. LMS status is a mapping: DRAFT=draft, PENDING_REVIEW=pending_approval, APPROVED=published, REJECTED=rejected, SUSPENDED=suspended, ARCHIVED=archived. |
| Modules/lessons/materials | Existing tables + columns (module description; lesson_type/external_url; material course-level + kind + uploaded_by, lesson_id nullable). `sort_order` is the persisted order (exposed as `order_index`). |
| Enrolment/progress | Existing tables + columns (enrollment last_accessed_at; progress video position/duration/watch %). Unique constraints already present. |
| Quizzes | Existing Assessment* tables extended (see above). |
| Announcements/reports | Existing tables extended/reused. |
| XP/streaks/badges/challenges | Phase 05 `award()` + `record_daily_activity()`; 3 new config keys. |
| Payments | Existing sandbox/provider checkout untouched. |
| Notifications/audit/rate-limit/storage | Existing helpers. |
| Study time | Phase 05 `study_sessions` (server-timestamped, is_valid) + completed lesson durations for learning-hours aggregate. |

## Built new in Phase 06
New tables (`app/db/models_phase06.py`): `course_categories`,
`course_prerequisites`, `course_completion_configs`, `lesson_notes`,
`live_classes`, `live_class_join_events`, `attendance_records`,
`assignments`, `assignment_submissions`, `discussion_threads`,
`discussion_replies`, `course_certificates`.
New module `app/modules/phase06/` (prefix `/api/v1/lms`): course CRUD +
publish/moderation, categories, explore/detail, enrolment + My Learning,
lesson completion/heartbeat/notes/resume, materials, live classes +
provider adapter (external-link + env-API stub `not_configured`),
attendance, assignments, quizzes, completion evaluation + certificates,
announcements/discussions/reports/moderation, student/teacher/admin LMS
dashboards. Config: `COURSE_MODERATION_ENABLED` (default **false** — verified
teacher publish goes straight to published; when true publish ->
pending_approval and admin approve/reject), `LIVE_MEETING_PROVIDER`,
`LIVE_MEETING_API_BASE_URL`, `LIVE_MEETING_API_KEY`, `LMS_MAX_UPLOAD_MB`.

## Legacy / deliberately unchanged
- Legacy `/courses`, `/assessments`, `/teachers/me/services`, classroom,
  payments endpoints keep working; frontend should use `/lms` for Phase 06
  screens. Known legacy divergences (documented, not silently "fixed"):
  legacy publish always goes to PENDING_REVIEW; legacy module/lesson edits
  on an APPROVED course force re-review; legacy material upload is
  PDF/image-only. One intentional change: legacy lesson-complete now runs
  the Phase 06 completion evaluation (default config = 100% lessons, so
  existing behaviour/tests are unchanged unless a teacher configured
  stricter requirements, which legacy previously bypassed).
- WebRTC classroom: experimental P2P mesh; TURN/SFU unconfigured unless env
  set. Not used for LMS live classes.
- Demo teacher `rating_avg/rating_count` are seed aggregates on the teacher
  profile; course detail never presents them as course ratings.
