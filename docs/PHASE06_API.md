# Phase 06 LMS — API Contract (frontend build target)

Backend only phase. All LMS endpoints are under `/api/v1/lms`. Legacy
`/api/v1/courses`, `/api/v1/assessments`, `/api/v1/payments`,
`/api/v1/classroom`, `/api/v1/notifications`, `/api/v1/phase05/*` keep
working unchanged (except legacy lesson-complete now runs Phase 06
completion evaluation; default config = old behaviour).

## Conventions
- Auth: `Authorization: Bearer <access_token>` (existing auth). Roles:
  STUDENT, TEACHER, ADMIN. "Owner" = the teacher who owns the course.
  "Enrolled" = enrolment ACTIVE or COMPLETED (PENDING_PAYMENT grants no
  content access).
- Lists: `{"items": [...], "total": n}` (explore adds `limit`/`offset`).
- Errors: `{"detail": "message"}` with 400 validation, 401 unauthenticated,
  403 forbidden, 404 not found/hidden, 409 conflict, 410 revoked,
  413 too large, 415 bad file type, 429 rate limited, 503 provider
  not configured. Two structured errors: publish validation and
  prerequisite-block return `detail: {"message": ..., "problems": [...]}` /
  `{"message": ..., "missing_prerequisites": [{"id","title"}]}`;
  env-provider refusal returns `detail: {"message","provider_status","detail"}`.
- Datetimes ISO-8601 UTC. Prices are whole PKR integers; `is_free` = price 0.
- LMS enums are lower_snake strings (below). Course objects also carry the
  legacy `status` (DRAFT/PENDING_REVIEW/APPROVED/REJECTED/SUSPENDED/ARCHIVED)
  beside `lms_status`; build UI on `lms_status`.

## Enums
- course `lms_status`: draft | pending_approval | published | rejected |
  suspended | archived
- `difficulty`: beginner | intermediate | advanced | all_levels
- `prerequisite_mode`: warn | block
- `lesson_type`: video | text | pdf | presentation | external | file
- enrolment `status`: ACTIVE | COMPLETED | PENDING_PAYMENT | CANCELLED
- live class `state` (computed): scheduled | live_window | ended | cancelled;
  `provider_type`: external_link | env_api
- attendance `status`: present | absent | late | excused
- assignment `status`: draft | published | archived;
  `submission_type`: text | file | either
- submission `status`: submitted | under_review | evaluated |
  revision_required; `display_status` adds pending (no submission) and
  late (submitted after deadline, `is_late: true`)
- quiz question `question_type`: mcq | true_false | short_answer;
  `results_visibility`: immediate | after_grading | hidden;
  attempt `status`: IN_PROGRESS | SUBMITTED | EXPIRED;
  `grading_status`: auto_graded | pending_manual | graded
- certificate `status`: valid | revoked
- report `target_type`: discussion_thread | discussion_reply |
  course_announcement | course; decision: hide | remove | resolve | dismiss

## Config / honesty
- `COURSE_MODERATION_ENABLED` (default **false**): verified teacher publish
  goes straight to published. When true, publish -> pending_approval and an
  admin must approve/reject (reason required to reject/suspend).
- Unverified teachers can create/edit drafts only; publish returns 403 with
  an explanation, and course create returns `publish_block_reason`.
- Paid enrolment: enrol returns `status: PENDING_PAYMENT` plus a `payment`
  object pointing at the EXISTING sandbox checkout
  (`POST /api/v1/payments/checkout {"course_service_id": id}` then
  `POST /api/v1/payments/{transaction_id}/sandbox-pay {"outcome":"success"}`),
  labelled SANDBOX. Real provider checkout/webhooks settle into the same
  enrolment activation. No LMS-specific payment endpoint exists.
- Live classes: `GET /lms/live-classes/provider-status` reports
  external_link ready, env_api `not_configured` until
  LIVE_MEETING_PROVIDER/API_BASE_URL/API_KEY are set (creation then still
  refused as `configured_not_implemented` — no vendor client is bundled and
  no meeting link is ever faked), and the legacy WebRTC classroom as
  experimental P2P (TURN/SFU unconfigured by default).
- Course `rating` is `{"average","count"}` from real course reviews only,
  else `null`. Never render a rating when null.
- XP: lesson 20, module 25, assignment evaluated 30, quiz pass 40, course
  complete 100, enrol 10 (admin-configurable via Phase 05 XP config). Each
  award is once-only; responses include `xp_award` (`{awarded, points,
  total_xp, evaluation}` or null) where relevant. There is no XP endpoint.
- Certificate PDF is generated server-side (hand-written minimal PDF;
  reportlab is not a backend dependency).

## Core shapes

### Course (list/detail/mine/admin)
```json
{
  "id": "uuid", "title": "...", "description": "...",
  "status": "APPROVED", "lms_status": "published",
  "price_pkr": 0, "is_free": true,
  "category": {"id","name","slug","description","is_active","sort_order"} | null,
  "category_id": "uuid|null", "subject": "Programming|null",
  "level_code": "BS|null", "difficulty": "beginner|null",
  "objectives": ["..."], "prerequisites_text": "...|null",
  "prerequisite_mode": "warn",
  "prerequisite_courses": [{"id","title"}],
  "language": "English", "mode": "ONLINE",
  "total_duration_minutes": 120,
  "thumbnail_url": "/api/v1/files/public/<key>|null",
  "is_demo": false,
  "teacher": {"id","user_id","full_name","headline","verification_status"},
  "enrolled_count": 0, "modules_count": 2, "lessons_count": 4,
  "rating": {"average": 4.5, "count": 2} | null,
  "published_at": "iso|null", "created_at": "iso", "updated_at": "iso",
  "moderation_note": "owner/admin only, else null",
  "can_publish": false,
  // student viewers only:
  "enrolled": true, "enrollment_status": "ACTIVE|null",
  "progress": {"total_lessons","completed_lessons","percent","next_lesson_id"} | null,
  "missing_prerequisites": [{"id","title"}]
}
```
Detail (`GET /lms/courses/{id}`) adds `modules` (curriculum, below),
`course_materials` (metadata list, full-access viewers only, else []), and
`completion` (breakdown) for enrolled students. Non-enrolled viewers of a
published course get the outline: lesson `content`/`video_url`/
`external_url` are null and `accessible: false`, except preview lessons.
Unpublished courses 404 for everyone except owner/admin/enrolled/pending.

### Curriculum module / lesson
```json
{"id","title","description","order_index",
 "lessons": [{"id","module_id","title","lesson_type","order_index",
   "duration_minutes","is_preview","accessible","completed",
   "content": "sanitized HTML/text|null",
   "video_url": "original URL|null",
   "video_provider": "youtube|vimeo|mp4|null",
   "video_embed_url": "embed URL (mp4 = the URL itself)|null",
   "external_url": "https URL|null",
   "video_position_seconds": 0, "video_duration_seconds": null,
   "watch_percent": 0, "materials": [Material]}]}
```
Video URLs accepted: https .mp4, youtube.com/watch|embed, youtu.be,
vimeo.com/<id>. Anything else 400. Text content is server-sanitized
(small tag allowlist); still render defensively.

### Material
```json
{"id","title","lesson_id|null","course_id","material_kind":
 "pdf|image|presentation|document","original_filename","content_type",
 "size_bytes","is_demo","created_at",
 "download_url": "/api/v1/lms/materials/{id}/download"}
```
Uploads are multipart `title` + `file`. Allowed extensions (extension +
magic bytes + size, max LMS_MAX_UPLOAD_MB default 25): pdf, png, jpg, jpeg,
webp, ppt, pptx, doc, docx, txt, md, csv, xlsx. Download requires
owner/admin/enrolled; files are never publicly URL-addressable.

### Enrol response
Free/already-paid: `{"id","course_id","status":"ACTIVE","price_pkr",
"warnings":[...],"payment":{"required":false}}`.
Paid: `status:"PENDING_PAYMENT"`, `payment:{"required":true,
"mode":"sandbox","sandbox_label":"SANDBOX — ...",
"checkout_url":"/api/v1/payments/checkout",
"checkout_body":{"course_service_id":id},"then":"POST ..."}`.
`warnings` contains `{"type":"prerequisite_incomplete",
"missing_prerequisites":[...]}` in warn mode. Duplicate enrolment 409;
block mode with missing prerequisites 403 (structured detail).

### Progress / completion
`progress`: `{"total_lessons","completed_lessons","percent","next_lesson_id"}`.
Completion breakdown (`GET .../progress`, detail, evaluate-completion):
```json
{"course_id","config":{"course_id","required_lesson_percent",
  "require_all_assignments","require_all_quizzes_passed",
  "min_attendance_percent"},
 "lessons":{...progress,"required_percent","met"},
 "assignments":{"published","evaluated","required","met"},
 "quizzes":{"published","passed","required","met"},
 "attendance":{"marked","counted","attended","percent","by_status",
  "required_percent","met"},
 "complete": false}
```
Defaults: 100% lessons, assignments/quizzes/attendance not required.
Attendance percent excludes excused from the denominator; null when
nothing counted. `POST /evaluate-completion` returns
`{"breakdown","enrollment_status","completed_at","xp_award","certificate"}`.
Lesson complete returns `{"lesson_id","completed","progress","xp_award",
"module_xp_award","enrollment_status","completion"}`.
Heartbeat body `{"position_seconds","duration_seconds"}` returns
`{"lesson_id","video_position_seconds","video_duration_seconds",
"watch_percent","completed","completed_now","completion"}`; server caps
position (duration, monotonic percent, seek allowance) and >=90% completes.
Resume returns `{"course_id","progress","lesson": Lesson|null}` with saved
video position. Notes: `PUT/GET .../lessons/{id}/note` -> `{"lesson_id",
"body","updated_at"}` (own notes only).

### Live class
```json
{"id","course_id","course_title","module_id","host_user_id","title",
 "description","starts_at","ends_at","duration_minutes","timezone",
 "provider_type","state","is_demo","started_at","ended_at","cancelled_at",
 "participant_url": "enrolled/host/admin only, null when cancelled",
 "recording_url": "enrolled/host/admin only",
 "join_window_opens_at": "starts_at - 15min",
 // host/admin ONLY (key absent for students):
 "host_url","provider_meeting_id","provider_status"}
```
Create body: `{"title","description?","module_id?","starts_at" (ISO with
offset),"duration_minutes","timezone" (IANA),"provider_type",
"participant_url","host_url?"}`. Meeting URLs must be https on
zoom.us / meet.google.com / teams.microsoft.com / teams.live.com
(subdomains allowed). PATCH reschedules/edits (notifies enrolled on
reschedule); cancel/start/end are POSTs; `PUT .../recording
{"recording_url"}` only after the class ends.
Join (`POST .../join`): enrolled students only, from 15 min before start
until scheduled end; host anytime before end. Returns the live-class
object plus `{"join_url","attendance_marked":false,"attendance_note"}`.
Joining NEVER marks attendance.
Attendance roster (`GET .../attendance`, owner/admin):
`{"live_class_id","items":[{"student_id","full_name","status|null","note",
"marked_by","join_events"}],"summary":{present,absent,late,excused},
"unmarked":n}`. Mark bulk `PUT .../attendance {"records":[{"student_id",
"status","note?"}]}` or single `PUT .../attendance/{student_id}`.
Student: `GET /my-attendance[?course_id]` -> `{"percent","marked",
"attended","by_status","history":[...]}`;
`GET /courses/{id}/my-attendance` -> attendance aggregate.

### Assignment / submission
Assignment: `{"id","course_id","module_id","title","instructions",
"deadline","max_marks","allowed_formats":["txt","pdf"],
"submission_type","allow_update_before_deadline","status",
"reference_material_id","is_demo","created_at"}`; student list/detail adds
`my_submission` + `my_status`. Create body mirrors it plus `"publish":bool`.
Submit is multipart: `text_body` and/or `file`. Late first submissions are
accepted with `is_late:true`; updates follow
`allow_update_before_deadline` + deadline; `revision_required` may always
resubmit; evaluated cannot resubmit (409).
Submission: `{"id","assignment_id","student_id","student_name","text_body",
"original_filename","content_type","size_bytes","has_file","download_url",
"submitted_at","is_late","status","display_status","marks","feedback",
"evaluated_at"}`. Evaluate `POST /submissions/{id}/evaluate
{"marks","feedback?"}` (marks 0..max_marks, else 400) returns submission +
`xp_award` + `completion`. Also `under-review`, `request-revision
{"feedback"}`. Teacher list `GET /assignments/{id}/submissions` ->
`{"items","summary":{"enrolled","submitted","pending","late","evaluated",
"under_review","revision_required"}}`. Students only ever see their own
submission/marks (others 404).

### Quiz / attempt
Quiz: `{"id","course_id","course_title","title","description",
"duration_minutes","max_attempts","pass_percent","available_from",
"available_until","results_visibility","is_published","is_demo",
"questions_count","total_points","created_at"}`; students also get
`attempts_used/attempts_remaining/best_percent/passed`. Owner detail adds
`questions` WITH `correct_option_index/correct_answer_text/explanation`.
Create body adds `questions:[{"prompt","question_type","options",
"correct_option_index","correct_answer_text","explanation","points"}]`
(true_false options are forced to ["True","False"], correct 0=True;
short_answer needs correct_answer_text as grader reference) + `"publish"`.
Start attempt `POST /quizzes/{id}/attempts` -> attempt + `deadline` +
`questions` WITHOUT any correct-answer fields. Server timer: submit after
`started_at + duration + 60s` grace -> 409 and attempt EXPIRED. Attempt
limit counts submitted attempts; one in-progress attempt at a time.
Submit body `{"answers":[{"question_id","selected_option_index?",
"text_answer?"}]}`. Objective questions auto-grade; any short_answer ->
`grading_status:"pending_manual"`, `passed:null`, results hidden until
graded. Attempt shape: `{"id","quiz_id","quiz_title","course_id",
"student_id","status","grading_status","started_at","submitted_at",
"deadline","results_visible","score_points","max_points","percent",
"passed","answers":[{"question_id","selected_option_index","text_answer",
"is_correct","awarded_points","grader_feedback","correct_option_index?",
"explanation?"}]}` — score/answers are null/[] when results are not
visible (`hidden` never shows students; `after_grading` shows once graded;
`immediate` shows after submit unless manual grading is pending).
Grading: `GET /quizzes/{id}/grading-queue` (owner/admin; includes
`reference_answer`), `POST /quiz-attempts/{id}/grade
{"grades":[{"question_id","awarded_points","feedback?"}]}` (partial
grading allowed; finalizes when all short answers graded, then XP/completion).
Questions cannot change once attempts exist (409).

### Certificate
`{"id","student_id","course_id","verification_id":"SB-XXXXXXXXXXXX",
"verification_hash","name_on_certificate","course_title","issued_at",
"status","revoked_at","revoke_reason","download_url","verify_url"}`.
`GET /certificates/mine` (student), `GET /certificates/{id}` +
`/download` (PDF; owner/admin only, 410 when revoked).
Public `GET /certificates/verify/{verification_id}` (no auth) ->
`{"verification_id","valid","status","name_on_certificate","course_title",
"issued_at"}` only. Admin list/revoke (reason required, audited).

### Announcements / discussions / reports
Announcement `{"id","course_id","title","body","created_by","is_hidden",
"created_at"}` (+`notified_students` on create; enrolled are notified).
Thread `{"id","course_id","lesson_id","author_id","author_name","title",
"body","is_hidden","replies_count","created_at","replies?":[...]}`;
reply `{"id","thread_id","author_id","author_name","body","is_hidden",
"created_at"}`. Enrolled + owner + admin only. Teacher hides own-course
content (`POST .../hide {"reason?"}`); author/owner/admin can delete.
Report create `{"target_type","target_id","reason"}`; admin queue
`GET /admin/reports?status=open`; decision `POST
/admin/reports/{id}/decision {"decision","note?"}` — hide/remove applies
to the target (course hide = suspend, remove = archive), all audited.

### Dashboards
- `GET /dashboard/student`: enrolled/in-progress/completed/pending-payment
  counts, overall_progress_percent, learning_time
  `{study_session_minutes, completed_lesson_minutes, total_minutes,
  total_hours, method}` (valid Phase 05 study sessions + completed lesson
  durations), total_xp, upcoming_live_classes, pending_assignments,
  recent_quiz_results, attendance overview, certificates count,
  continue_learning (course + progress + last lesson/access).
- `GET /dashboard/teacher`: published/total courses, courses_by_status,
  enrolled_students (unique), upcoming_live_classes,
  pending_assignment_evaluations, pending_quiz_grading, per_course
  analytics. `GET /courses/{id}/analytics` (owner/admin): enrollments,
  pending_payment, completed, completion_rate_percent,
  average_quiz_percent, attendance_percent (nulls when no data).
- `GET /dashboard/admin`: moderation_enabled, course_review_queue,
  courses_by_status, categories count, enrollments overview,
  reported_content, assignments overview, live_classes overview,
  certificates overview, learning_analytics.

### Categories / admin courses
Category `{"id","name","slug","description","is_active","sort_order"}`;
public list shows active only. Admin create/patch/delete (delete 409 while
in use — deactivate instead). Admin courses `GET /admin/courses?status=
<lms_status>`; approve (pending/suspended), reject (pending, reason
required), suspend (published, reason required), restore (suspended).
All admin actions are audit-logged and notify the teacher.

## Endpoint index
| Method | Path |
|---|---|
| POST | `/api/v1/lms/admin/categories` |
| DELETE | `/api/v1/lms/admin/categories/{category_id}` |
| PATCH | `/api/v1/lms/admin/categories/{category_id}` |
| GET | `/api/v1/lms/admin/certificates` |
| POST | `/api/v1/lms/admin/certificates/{certificate_id}/revoke` |
| GET | `/api/v1/lms/admin/courses` |
| POST | `/api/v1/lms/admin/courses/{course_id}/approve` |
| POST | `/api/v1/lms/admin/courses/{course_id}/reject` |
| POST | `/api/v1/lms/admin/courses/{course_id}/restore` |
| POST | `/api/v1/lms/admin/courses/{course_id}/suspend` |
| GET | `/api/v1/lms/admin/reports` |
| POST | `/api/v1/lms/admin/reports/{report_id}/decision` |
| DELETE | `/api/v1/lms/announcements/{announcement_id}` |
| PATCH | `/api/v1/lms/announcements/{announcement_id}` |
| POST | `/api/v1/lms/announcements/{announcement_id}/hide` |
| POST | `/api/v1/lms/announcements/{announcement_id}/unhide` |
| DELETE | `/api/v1/lms/assignments/{assignment_id}` |
| GET | `/api/v1/lms/assignments/{assignment_id}` |
| PATCH | `/api/v1/lms/assignments/{assignment_id}` |
| GET | `/api/v1/lms/assignments/{assignment_id}/my-submission` |
| POST | `/api/v1/lms/assignments/{assignment_id}/publish` |
| GET | `/api/v1/lms/assignments/{assignment_id}/submissions` |
| POST | `/api/v1/lms/assignments/{assignment_id}/submit` |
| POST | `/api/v1/lms/assignments/{assignment_id}/unpublish` |
| GET | `/api/v1/lms/categories` |
| GET | `/api/v1/lms/certificates/mine` |
| GET | `/api/v1/lms/certificates/verify/{verification_id}` |
| GET | `/api/v1/lms/certificates/{certificate_id}` |
| GET | `/api/v1/lms/certificates/{certificate_id}/download` |
| GET | `/api/v1/lms/courses` |
| POST | `/api/v1/lms/courses` |
| GET | `/api/v1/lms/courses/mine` |
| DELETE | `/api/v1/lms/courses/{course_id}` |
| GET | `/api/v1/lms/courses/{course_id}` |
| PATCH | `/api/v1/lms/courses/{course_id}` |
| GET | `/api/v1/lms/courses/{course_id}/analytics` |
| GET | `/api/v1/lms/courses/{course_id}/announcements` |
| POST | `/api/v1/lms/courses/{course_id}/announcements` |
| GET | `/api/v1/lms/courses/{course_id}/assignments` |
| POST | `/api/v1/lms/courses/{course_id}/assignments` |
| GET | `/api/v1/lms/courses/{course_id}/completion-config` |
| PUT | `/api/v1/lms/courses/{course_id}/completion-config` |
| GET | `/api/v1/lms/courses/{course_id}/discussions` |
| POST | `/api/v1/lms/courses/{course_id}/discussions` |
| POST | `/api/v1/lms/courses/{course_id}/enroll` |
| POST | `/api/v1/lms/courses/{course_id}/evaluate-completion` |
| GET | `/api/v1/lms/courses/{course_id}/learn` |
| DELETE | `/api/v1/lms/courses/{course_id}/lessons/{lesson_id}` |
| PATCH | `/api/v1/lms/courses/{course_id}/lessons/{lesson_id}` |
| POST | `/api/v1/lms/courses/{course_id}/lessons/{lesson_id}/complete` |
| POST | `/api/v1/lms/courses/{course_id}/lessons/{lesson_id}/heartbeat` |
| POST | `/api/v1/lms/courses/{course_id}/lessons/{lesson_id}/materials` |
| POST | `/api/v1/lms/courses/{course_id}/lessons/{lesson_id}/move` |
| GET | `/api/v1/lms/courses/{course_id}/lessons/{lesson_id}/note` |
| PUT | `/api/v1/lms/courses/{course_id}/lessons/{lesson_id}/note` |
| GET | `/api/v1/lms/courses/{course_id}/live-classes` |
| POST | `/api/v1/lms/courses/{course_id}/live-classes` |
| GET | `/api/v1/lms/courses/{course_id}/materials` |
| POST | `/api/v1/lms/courses/{course_id}/materials` |
| POST | `/api/v1/lms/courses/{course_id}/modules` |
| POST | `/api/v1/lms/courses/{course_id}/modules/reorder` |
| DELETE | `/api/v1/lms/courses/{course_id}/modules/{module_id}` |
| PATCH | `/api/v1/lms/courses/{course_id}/modules/{module_id}` |
| POST | `/api/v1/lms/courses/{course_id}/modules/{module_id}/lessons` |
| POST | `/api/v1/lms/courses/{course_id}/modules/{module_id}/lessons/reorder` |
| POST | `/api/v1/lms/courses/{course_id}/modules/{module_id}/move` |
| GET | `/api/v1/lms/courses/{course_id}/my-attendance` |
| PUT | `/api/v1/lms/courses/{course_id}/prerequisites` |
| GET | `/api/v1/lms/courses/{course_id}/preview` |
| GET | `/api/v1/lms/courses/{course_id}/progress` |
| POST | `/api/v1/lms/courses/{course_id}/publish` |
| GET | `/api/v1/lms/courses/{course_id}/quizzes` |
| POST | `/api/v1/lms/courses/{course_id}/quizzes` |
| GET | `/api/v1/lms/courses/{course_id}/resume` |
| GET | `/api/v1/lms/courses/{course_id}/reviews` |
| POST | `/api/v1/lms/courses/{course_id}/reviews` |
| GET | `/api/v1/lms/courses/{course_id}/students` |
| POST | `/api/v1/lms/courses/{course_id}/thumbnail` |
| POST | `/api/v1/lms/courses/{course_id}/unpublish` |
| GET | `/api/v1/lms/dashboard/admin` |
| GET | `/api/v1/lms/dashboard/student` |
| GET | `/api/v1/lms/dashboard/teacher` |
| DELETE | `/api/v1/lms/discussion-replies/{reply_id}` |
| POST | `/api/v1/lms/discussion-replies/{reply_id}/hide` |
| DELETE | `/api/v1/lms/discussions/{thread_id}` |
| GET | `/api/v1/lms/discussions/{thread_id}` |
| POST | `/api/v1/lms/discussions/{thread_id}/hide` |
| POST | `/api/v1/lms/discussions/{thread_id}/replies` |
| GET | `/api/v1/lms/explore` |
| GET | `/api/v1/lms/live-classes/provider-status` |
| GET | `/api/v1/lms/live-classes/{live_id}` |
| PATCH | `/api/v1/lms/live-classes/{live_id}` |
| GET | `/api/v1/lms/live-classes/{live_id}/attendance` |
| PUT | `/api/v1/lms/live-classes/{live_id}/attendance` |
| PUT | `/api/v1/lms/live-classes/{live_id}/attendance/{student_id}` |
| POST | `/api/v1/lms/live-classes/{live_id}/cancel` |
| POST | `/api/v1/lms/live-classes/{live_id}/end` |
| POST | `/api/v1/lms/live-classes/{live_id}/join` |
| PUT | `/api/v1/lms/live-classes/{live_id}/recording` |
| POST | `/api/v1/lms/live-classes/{live_id}/start` |
| DELETE | `/api/v1/lms/materials/{material_id}` |
| GET | `/api/v1/lms/materials/{material_id}` |
| GET | `/api/v1/lms/materials/{material_id}/download` |
| GET | `/api/v1/lms/my-assignments` |
| GET | `/api/v1/lms/my-attendance` |
| GET | `/api/v1/lms/my-learning` |
| GET | `/api/v1/lms/my-live-classes` |
| GET | `/api/v1/lms/my-quiz-results` |
| GET | `/api/v1/lms/quiz-attempts/{attempt_id}` |
| POST | `/api/v1/lms/quiz-attempts/{attempt_id}/grade` |
| POST | `/api/v1/lms/quiz-attempts/{attempt_id}/submit` |
| GET | `/api/v1/lms/quizzes/{quiz_id}` |
| PATCH | `/api/v1/lms/quizzes/{quiz_id}` |
| GET | `/api/v1/lms/quizzes/{quiz_id}/attempts` |
| POST | `/api/v1/lms/quizzes/{quiz_id}/attempts` |
| GET | `/api/v1/lms/quizzes/{quiz_id}/grading-queue` |
| POST | `/api/v1/lms/quizzes/{quiz_id}/publish` |
| POST | `/api/v1/lms/quizzes/{quiz_id}/questions` |
| DELETE | `/api/v1/lms/quizzes/{quiz_id}/questions/{question_id}` |
| POST | `/api/v1/lms/quizzes/{quiz_id}/unpublish` |
| POST | `/api/v1/lms/reports` |
| GET | `/api/v1/lms/submissions/{submission_id}` |
| GET | `/api/v1/lms/submissions/{submission_id}/download` |
| POST | `/api/v1/lms/submissions/{submission_id}/evaluate` |
| POST | `/api/v1/lms/submissions/{submission_id}/request-revision` |
| POST | `/api/v1/lms/submissions/{submission_id}/under-review` |
