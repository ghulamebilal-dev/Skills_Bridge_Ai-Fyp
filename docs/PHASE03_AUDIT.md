# Phase 03 Audit — what existed, what was reused, what was built

Audited `skillbridge-ai-phase02-dashboards` (Next.js 16 / React 19 / TS /
Tailwind 4 + FastAPI / SQLAlchemy, pytest 133, migration head `a7b8c9d0e1f2`)
before building. Phase 03 was built in a copy
(`skillbridge-ai-phase03-student-journey`); Phase 01/02 code and ZIPs are
untouched.

## Already existed (inherited from earlier blueprint builds)

- **IRT primitives** `backend/app/modules/ai/adaptive_learning/irt.py`:
  1PL/2PL probability, Fisher information, EAP theta estimation on a grid,
  max-information selection, and a guarded Rasch calibration utility.
  Sound and already honest about uncalibrated parameters.
- **Legacy assessment system** (`models_phase2.py`): teacher-authored
  `Assessment`/`AssessmentQuestion` (with nullable IRT columns),
  `AssessmentAttempt`/`AssessmentResponse`, practice-vs-graded separation
  (answer-key-oracle protection), plus an `/adaptive` practice page and
  student onboarding placeholder routes (`/student/onboarding/profile`
  etc. from the blueprint UI).
- **Phase 02**: navy `RoleShell` + exact student sidebar, topbar
  search/bell/avatar, student dashboard with profile-completion ring,
  notifications table + read APIs, audit log, student profile fields
  (academic level, institution, interests, goals), seed/demo accounts.

## Reused

- IRT probability + Fisher information functions (imported, not duplicated).
- Auth/RBAC (`require_roles`), audit + notify helpers, notification UI.
- `RoleShell`, `SectionCard`, `ProgressBar`, phase02 `Notice`, UI primitives,
  hero illustration asset, TanStack Query patterns.
- StudentProfile as the sync target for academic level / institution /
  interests / goals (single source of truth, no divergent duplicates).

## Built new (Phase 03)

- `backend/app/db/models_phase03.py` + migration `b8c9d0e1f2a3`:
  `student_onboarding`, `student_preferences`, `skill_questions`,
  `skill_attempts`, `skill_responses`, `skill_category_results`.
- `backend/app/modules/phase03/`: `question_bank.py` (90 authored CS MCQs,
  10 categories x 3 easy/3 medium/3 hard, explanations), `engine.py`
  (provisional params, onboarding prior, EAP with prior mean, coverage-
  constrained max-information selection, stopping rule, results builder),
  `router.py` (`/api/v1/phase03/*`, student-only, answer-key protection).
- Frontend: `lib/phase03.ts`, `components/phase03.tsx` (onboarding wizard,
  assessment runner, results/skill analysis, preferences wizard, dashboard
  journey cards), routes `/student/onboarding`, `/student/assessment`
  (replaces the blueprint re-export), `/student/assessment/results`,
  `/student/preferences`; student dashboard integration; first-login
  routing of brand-new students into onboarding (Skip for Now always
  available).
- Seed hook: question bank seeds idempotently with the existing seed
  command; also auto-seeds on first assessment start / bank-info.

## Legacy paths left untouched, and why

- Teacher-authored graded/practice assessments (`/assessments`,
  `/adaptive`, learning module) keep working exactly as before. The Phase 03
  skill assessment is a separate platform-owned item bank with its own
  tables so graded-assessment integrity rules (no answer-key oracle) are
  not weakened and category coverage can be guaranteed.
- Blueprint onboarding placeholder routes remain; the Phase 03 wizard at
  `/student/onboarding` is the functional flow.
- No Phase 4 work: no recommendation engine, teacher/mentor/course
  recommendations, learning-path generation, virtual classroom,
  gamification, or mental-health screening logic was added. Existing
  inherited functionality was not removed.
