# Phase 2 workflows

## Course workflow

1. Teacher creates a `COURSE` listing (Phase 1 service flow) → status
   `PENDING_REVIEW`; adds modules → lessons → materials (private bucket).
2. Teacher submits for review (`POST /courses/{id}/publish`); admin approves
   the listing (Phase 1 moderation) → course becomes public. Unpublish
   returns it to `DRAFT`.
3. Students discover approved courses of verified teachers, preview marked
   lessons, enroll (unique per student+course; paid courses stay PENDING_PAYMENT
   with content locked until sandbox checkout succeeds, full refund
   revokes access; free courses activate immediately), access lesson
   content/materials (enrollment-gated,
   authenticated download), mark lessons complete.
4. Progress = completed lessons / total lessons from `lesson_progress`
   rows — never fabricated. Resume uses `next_lesson_id` / `last_lesson_id`.
   100% completes the enrollment and awards XP once.

## Assessment workflow

1. Teacher/admin creates an assessment (MCQ questions, options, correct
   index, difficulty, topic, duration, max attempts, pass %) and publishes.
2. Eligible students start an attempt (course-linked assessments require
   enrollment; level-restricted assessments check the student's level).
   One in-progress attempt at a time; submitted attempts count toward
   `max_attempts`.
3. Questions are served **without** correct answers. Submission is
   validated server-side: duplicate answers, foreign/invalid question IDs,
   invalid options, incomplete submissions (when required) and late
   submissions (server clock, duration + 60s grace) are rejected.
4. Scoring stores per-question responses (`assessment_responses`) — the
   response history for adaptive learning and future IRT calibration —
   updates knowledge gaps, awards XP, and notifies the student.

## Adaptive learning (baseline, not IRT)

Topic/difficulty accuracy, knowledge gaps (OPEN < 60%, IMPROVING < 80%,
RESOLVED ≥ 80%) and a difficulty-weighted baseline ability score are
computed transparently from real responses. The IRT interface
(`app/modules/ai/interfaces.py: IrtModel`, 1PL/2PL) and nullable item/theta
columns are ready for calibration; **no IRT model is trained or deployed**
and the API says so (`irt.theta_estimate: null`).

Learning paths and teacher recommendations use documented baseline rules
(interests, level, budget, language, rating, weak topics, goals, course
progress) and every suggestion carries its reasons. They are labelled
`baseline_rules (not machine learning)` everywhere.

## Research mentorship workflow

Verified teachers opt in as mentors with research domains → students
discover/search by domain → request (one active request per mentor) →
mentor confirms/rejects → sessions scheduled/completed (XP) → research
goals tracked → projects with owner-added collaborators and
membership-gated document sharing. No autonomous-research claims.

## Virtual classroom configuration

Real WebRTC peer-to-peer media; signaling (offer/answer/ICE/chat) relayed
over an authenticated WebSocket (`/api/v1/classroom/ws/{id}?token=…`),
participant-authorized, with attendance (`joined_at`/`attended`/`left_at`)
and session history.

Environment: `WEBRTC_STUN_URLS`, `WEBRTC_TURN_URL`,
`WEBRTC_TURN_USERNAME`, `WEBRTC_TURN_CREDENTIAL`, `SFU_PROVIDER`.

- **No TURN configured:** STUN-only P2P works on most networks; strict
  NAT/firewalls may block media. The API returns a `limitation` message
  and the UI displays it — no fake video.
- **Large sessions:** mesh P2P does not scale; integrate an SFU
  (LiveKit/mediasoup) behind `SFU_PROVIDER` in a later phase.
- **Multi-replica:** the in-process signaling hub must move to Redis
  pub/sub; media never passes through the backend.

## Sandbox payments

Checkout for a booking or course creates a `PENDING` sandbox transaction
(`is_sandbox=true`, provider `sandbox`, unique reference). `sandbox-pay`
simulates success/failure; refunds simulate partial/full refunds. Teacher
earnings and the admin overview aggregate these records. **No card data is
accepted or stored and no real money moves.** A real PSP plugs in behind
checkout/confirm with webhook verification later.

## Notifications & email

In-app notifications with unread counts cover bookings, trials, enrollment,
assessment results, milestones/badges/challenges, mentorship, wellbeing
appointments, classroom scheduling, payments and admin announcements.
Email uses SMTP when configured (`SMTP_*`); otherwise messages are logged
and **never reported as sent**. Redis is provisioned for future background
jobs; current code paths work without it and health reports Redis status
honestly.
