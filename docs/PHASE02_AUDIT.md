# Phase 02 Audit — Role-Based Dashboards & Profile Management

Audited 2026-12-21 before development. Source: Phase 01 exact-UI build
(`skillbridge-ai-phase01-exact-ui`, Next.js 16/React 19/TS/Tailwind 4 +
FastAPI/SQLAlchemy, Alembic head `f1a2b3c4d5e6`, 119 backend tests,
Playwright 27/27 on SQLite). Phase 02 work happens in a copy,
`skillbridge-ai-phase02-dashboards`; Phase 01 code and ZIP are untouched.

## Already functional in Phase 01 (reused, not rebuilt)

- Auth: register/login/2FA/refresh/logout, email verification, forgot/reset
  password, `GET/PATCH /auth/me`, student-profile PUT, avatar upload
  (`POST /auth/me/avatar`, type-validated, public bucket serving).
- Role profiles: student (level, institution, goals, interests), teacher
  (`/teachers/me` GET/PUT, credentials upload, services, availability table),
  psychologist (`/wellbeing/psychologists/me` GET/PUT, availability table,
  appointments), researcher (`/researcher/me` GET/PUT, dashboard,
  mentorship requests accept/decline, public verified directory).
- Notifications table + list/mark-read/read-all; notify() helper already used
  for verification, mentorship, account-status events.
- Admin: stats, user list/search/suspend/activate, unified verification
  requests + approve/reject for teacher/psychologist/researcher,
  credential download (audit-logged), listings moderation, audit logs,
  content/settings pages.
- Learning data: courses/enrolments/progress/assessments/gamification tables
  and student/teacher dashboard endpoints; earnings (sandbox) endpoint.
- Frontend: navy `RoleShell` sidebar + bell with unread badge, role
  dashboards, profile/settings/notifications pages, Phase 01 landing/auth.

## Gaps filled in Phase 02

Backend:
- Missing profile fields + Alembic migration: teacher hourly price/expertise,
  researcher academic background/publications/weekly availability,
  psychologist qualifications/verification note/weekly availability.
- Unified Phase 02 APIs (`/api/v1/phase02/…`): role dashboard aggregates
  (real DB counts/series, profile completion, system health), unified
  profile GET/PUT per role, change password (revokes refresh tokens),
  avatar delete, weekly availability editor API for all three professional
  roles, role-scoped topbar search, admin user detail and verification
  detail (qualifications/license/publications/credentials, audit-logged).
- Verification reject now requires a reason; reason is stored, notified to
  the professional, and audit-logged.
- Privacy regression tests: admin cannot reach mental-health screening data;
  psychologist license appears only in own profile + admin verification
  detail, never in general lists/search.

Frontend:
- Sidebar navigation exactly per Phase 02 brief for all five roles; topbar
  with real search dropdown, notification bell dropdown, avatar/name/role
  menu; mobile drawer navigation.
- Five dashboard overviews rebuilt to the approved showcase layout
  (welcome banner + tagline, stat cards, blue charts, recent activity,
  notifications, verification status, admin stat row/activity table/
  verification card/system health) using real API data — showcase numbers
  are illustrative and are never hardcoded.
- Profile management pages per role (all brief fields, avatar
  upload/replace/remove, availability editor, change password in settings),
  role-filtered admin management pages, verification detail + reject-reason
  flow, labelled later-phase placeholders only where no working page exists.

## Not in scope (unchanged)

No new adaptive assessment, AI recommendation, virtual classroom,
gamification, or mental-health screening business logic was added; existing
functionality from the inherited codebase was preserved. Phase 3 not started.
