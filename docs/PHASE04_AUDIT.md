# Phase 04 Audit — what existed, what was reused, what was built

Audit of `skillbridge-ai-phase03-student-journey` (pytest 145, Alembic head
`b8c9d0e1f2a3`) before Phase 04 development. Phase 04 code lives in
`skillbridge-ai-phase04-recommendations`; Phase 01–03 code and ZIPs untouched.

## Already existed and was reused

- **Embedding infrastructure** — `app/modules/ai/embeddings/providers.py`:
  deterministic signed-hashing embedder (384-dim, labelled in its own docstring
  as a lexical baseline, *not* a semantic model), optional lazy
  sentence-transformers adapter, and a `cosine()` helper. Phase 04 wraps this
  provider instead of writing a second embedder, and surfaces the honest label
  "hashing embeddings (lexical-semantic approximation, not a trained semantic
  model)" in the API methodology block and architecture doc. A real semantic
  provider can be plugged in via `AI_EMBEDDING_PROVIDER=sentence_transformers`.
- **Baseline recommendation engine** — `app/modules/ai/recommendations/engine.py`:
  transparent weighted scoring for teachers/courses with hard eligibility
  (verified teacher, approved listing, not enrolled), score breakdowns and
  reasons, weights from `AI_REC_WEIGHT_*` settings. Phase 04 keeps those legacy
  AI-router endpoints working and reuses the eligibility/breakdown patterns, but
  builds the Phase 04 hybrid engine as a new modular package because the
  baseline has no content embeddings, no collaborative filtering, no mentors,
  no resources, no feedback loop, no learning paths and no persisted runs.
- **Student journey data (Phase 03)** — `StudentOnboarding`,
  `StudentPreferences` (goals/budget/mode/availability/research),
  `SkillAttempt` (theta/score/level) and `SkillCategoryResult`
  (strong/intermediate/weak per category) are the primary personalization
  inputs; Phase 04 reads them, never duplicates their storage.
- **Profiles and catalog data (Phase 01/02)** — `TeacherProfile`
  (hourly price, expertise, rating, teaching mode, subjects/skills/levels,
  availability, services), `ResearcherProfile` (research interests, expertise,
  publications, weekly availability, verification), `TeacherService` courses,
  `Enrollment`, `Favourite`, `Review`, `ResearcherMentorshipRequest`
  (express-interest reuses this flow; no new booking/messaging system).
- **Interaction signals already in the DB** — enrolments, favourites, reviews
  and mentorship requests are real collaborative-filtering signals; Phase 04
  derives CF input from them plus its own saved/feedback/signal tables. No
  interaction history is fabricated and none is seeded.
- **Frontend shell** — Phase 02 `RoleShell` (navy sidebar/topbar), Phase 03
  journey components and dashboard; Phase 04 adds a Learning Path nav item and
  new pages in the same design system. The old `/student/recommendations` and
  `/student/learning-path` routes were blueprint placeholder re-exports
  (marketplace / legacy learning-path page) and are replaced by real pages.

## Gaps Phase 04 filled (new code)

- `app/db/models_phase04.py` + migration `c9d0e1f2a3b4`: student learning
  profile snapshots, sample-catalog resources, recommendation runs/records,
  saved recommendations, feedback, interaction signals, learning paths and
  milestones.
- `app/modules/phase04/` modular services: profile analysis, embeddings
  wrapper, content-based, collaborative, rules, hybrid ranking, explanations,
  learning-path generator, catalog provider layer, orchestration service,
  offline evaluation, router (`/api/v1/phase04/*`, student-only).
- A clearly labelled **SkillBridge Sample Catalog** of internal learning
  resources/courses (`provider='SkillBridge Sample Catalog'`, `is_sample`)
  because the real course catalog is thin (seeded demo courses only). No
  external providers, prices or ratings were invented; real teacher-created
  approved courses rank alongside sample items and are labelled by source.
- Frontend recommendation overview/teachers/courses/mentors/resources/saved/
  detail pages, personalized learning-path page with download, and student
  dashboard integration.

## Legacy left untouched (and why)

- Legacy AI assistant/RAG/adaptive-practice/recommendation endpoints, teacher-
  authored graded/practice assessments, gamification, classroom, wellbeing and
  payments modules: out of Phase 04 scope, preserved as-is. Phase 04 adds no
  virtual classroom, live video, course delivery, gamification, mental-health
  screening, psychologist consultation or wellbeing analytics, and no
  psychologist recommendations.
- `RecommendationResult` (Phase 2 table) still records legacy baseline
  recommendations; Phase 04 uses its own run/record tables so score breakdowns,
  explanations, profile versions and feedback state are first-class.
