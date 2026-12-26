# LMS and Live Class — Phase 06

## Live-class provider architecture (honest state)

There is **no fake in-app video**. Live classes use a provider adapter
(`backend/app/modules/phase06/providers.py`) with two modes:

1. **External-link provider (working today).** The teacher pastes their own
   Zoom / Google Meet / Microsoft Teams meeting URL when scheduling. The URL
   host is validated. The participant link is returned only to enrolled
   students (and the host teacher) inside the join window (from 15 minutes
   before start); the separate host link is never present in student API
   payloads. Joining opens the external provider. A join click is recorded as
   a join event (evidence only) and **never** marks attendance — attendance is
   marked by the teacher.
2. **Env-configured API provider (adapter boundary only).** Set
   `LIVE_MEETING_PROVIDER`, `LIVE_MEETING_API_BASE_URL`, `LIVE_MEETING_API_KEY`
   in `.env`. With no credentials the API honestly reports `not_configured`
   and meeting creation returns 503 rather than inventing a link. With keys
   set it reports `configured_not_implemented`: no vendor client is bundled,
   so wiring a real Zoom/Meet/Teams API still requires operator credentials
   and implementing the adapter calls (create meeting, host/participant URLs,
   status, recording link, cancel). Do not claim live video conferencing is
   operational until a real provider is connected and tested.

Recordings are teacher-added recording URLs after class, visible to enrolled
students only. The legacy WebRTC classroom (`/classroom`) remains experimental
peer-to-peer with TURN/SFU unconfigured; it is not the production live class.

## Payments honesty

Free courses enrol instantly. Paid courses create a `PENDING_PAYMENT`
enrolment that activates only after the existing checkout succeeds. In the
default configuration that checkout is a clearly labelled **SANDBOX** payment
— no real money moves. Real transactions require configuring an approved
payment provider (existing payments module / Stripe test-default) with live
keys; that has not been live-tested.

## Course completion rules

Completion is evaluated server-side per course configuration
(`course_completion_configs`): required lesson completion %, assignments
evaluated, quizzes passed, and optional minimum attendance %. Defaults match
the pre-Phase-06 behaviour (100% lessons). On completion the enrolment is
marked completed, course-completion XP is awarded once through the Phase 05
single XP ledger, badges are evaluated, and a certificate is issued with a
unique `SB-…` verification ID and SHA-256 hash. Certificates download as PDF
(hand-written minimal PDF 1.4; reportlab is not a backend dependency) and can
be verified publicly at `/verify-certificate/<id>` showing only minimal
fields. Admins can revoke a certificate with a reason (audit-logged); revoked
certificates verify as invalid and downloads return 410.

## File security

Materials and assignment files are validated by extension, magic bytes and
size (`LMS_MAX_UPLOAD_MB`, default 25), stored outside the public path, and
served only through authorized download endpoints (enrolled student, owning
teacher, or admin) with path-traversal protection. Virus scanning is **not
configured**; add a scanner hook in the upload path before production use.

## Gamification integration

Lesson/module/course completion, evaluated assignments and passed quizzes
award XP through the existing Phase 05 services with idempotent event keys —
revisiting lessons, toggling completion or retaking quizzes cannot farm XP.
There is no second XP system.
