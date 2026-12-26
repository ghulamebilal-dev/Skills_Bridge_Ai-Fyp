# Phase 07 Test Report — AI Teaching Assistant

Date: 2026-12-23 (PKT). Environment: build VM, SQLite (fresh DB created
by `alembic upgrade head` to `f7a8b9c0d1e2`, then `python -m app.seed`),
Firefox via Playwright, frontend production build
(`NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1`). **No LLM or
embedding provider was configured** (no env keys): all AI answers in the
smoke are the labelled course-grounded extractive fallback. Docker /
PostgreSQL / pgvector / Redis, live LLM/embeddings and Chrome were
**not run** — first `docker compose up` + `alembic upgrade head` on the
owner's machine, and any live-provider check with real keys, are still
pending and must not be called verified until then.

## Backend

Command: `cd backend && python -m pytest -q`.

Result: **236 passed** (214 pre-existing Phase 01–06 + 22 Phase 07 tests
in `tests/test_phase07_ai_assistant.py`: status/context honesty, grounded
chat + citations + modes + conversation CRUD, insufficient material and
two-student ACL, six-agent routing, programming no-execution, distress,
Roman Urdu, user + document prompt injection, teacher knowledge
ingestion/status/reindex/delete, course AI settings disable, study
generation all types + ownership, practice generate/submit/XP-once/cap,
insights evidence, assignment policy + integrity refusal, admin config
(no key) / usage / errors / index health, feature toggle 403, quota 429,
teacher FAQ threshold/privacy + usage, LLM provider mock success /
citation validation / error / timeout fallback, embedding API mock
success/error/timeout, retrieval evaluation fixture, migration
upgrade/downgrade/re-upgrade with legacy rows, and the integration
contract-alias test added in QA). 34 operations under
`/api/v1/phase07`; contract in `docs/PHASE07_AUDIT.md`.

Note: one full-suite attempt failed 99 tests because the VM `/tmp`
tmpfs filled up (test DBs/storage live there); after clearing it and
pointing `TMPDIR` at workspace disk the full suite passed 236/236. That
was an environment failure, not a code failure.

## Frontend

- `npm run typecheck` clean.
- `npm run lint`: 0 errors, 2 pre-existing `no-img-element` warnings in
  `phase03.tsx` (unchanged from Phase 05/06).
- `npm run build` (production) passes, including `/student/assistant`,
  `/expert/ai-assistant`, `/admin/ai`, and the `/assistant` +
  `/admin/ai-assistant` redirects.
- Live smoke `frontend/scripts/phase07-smoke.mjs` against the seeded
  backend (dev tokens on) + production frontend, separate demo
  student / teacher4 / admin accounts: **33/33 passed** on a fresh
  seeded DB. Workflow evidence: API setup (logins, seeded demo Python
  course found, student enrolled, assignment found); provider status
  honestly `configured=false` with the not-configured label; student
  hero + badge; grounded answer about seeded lesson content ("a name
  bound to a value") with citation cards (Sources + "Variables and
  types"); explanation-mode switch to step-by-step; quick prompt
  answered from real activity; conversation new/rename/search/delete;
  code attach explained statically ("never execute"); study notes
  generated with sources; flashcards generated and flipped to the
  answer; practice generated (intermediate, mixed), attempted and
  submitted with a score and XP awarded through the ledger
  (total XP 30 → 34 in the fresh-DB run); insights visible with
  evidence; assignment guidance banner + concept help with citations
  under `concepts_only`; teacher knowledge document uploaded and
  indexed (chunk count shown), AI-access toggled off and back on,
  course re-index started, FAQ aggregate privacy text with the
  threshold object rendered as "at least 3 students or 5 times" (no
  `[object Object]`), teacher usage aggregate visible; teacher set the
  assignment policy to `not_allowed` in the UI and the student's next
  assignment chat showed the 403 policy message in the UI; policy
  restored to `concepts_only`; admin `/admin/ai` provider status
  (Not configured), usage totals and index health visible with no key
  shown, config save succeeds with canonical feature keys; mobile
  390px assistant with zero horizontal overflow; Phase 1–6 regression
  spots (landing, student dashboard, LMS learning home, gamification
  achievements).
- Screenshots: `docs/screenshots/phase07/` — `assistant-chat.png`
  (image-style layout: navy sidebar, hero with robot motif/chips/"Ask.
  Learn. Excel.", conversations rail, chat, quick prompts + study
  tools), `citations.png`, `study-flashcards.png`, `practice.png`,
  `insights.png`, `teacher-ai.png`, `admin-ai.png`, `mobile.png`.
  Visually inspected against the reference: layout matches; the hero
  badge honestly reads "Course-grounded mode — AI provider not
  configured" and all names/numbers are real demo data, not the
  reference image's illustrative values. One iteration was made after
  inspection (opaque sticky header to remove ghosting, screenshot
  scroll positions, quota raised only when a repeat run needs it).

## Contract alignment fixes made in QA/integration

Frontend now sends canonical values and the backend also accepts legacy
aliases (canonical value stored/returned), covered by
`test_contract_aliases_accepted_canonical_returned`:

- Study types: FE `study_notes`/`mind_map_outline` → canonical
  `notes`/`outline` (labels kept; `terminology` added to the picker).
- Practice difficulty: FE `easy|medium|hard` → canonical
  `beginner|intermediate|advanced`; `conceptual` added to the FE type
  picker (backend already accepted it).
- Assignment policy: FE `guidance_only` → canonical `concepts_only`;
  `not_allowed` chat now returns **403** (no quota consumed, nothing
  stored) and the UI shows the policy message — previously it returned
  a refusal as assistant content.
- Admin quota: `daily_quota` canonical; `daily_limit` accepted as an
  alias on PUT and returned alongside `daily_quota` on GET.
- Feature toggles: FE `study_tools`/`code_help` → canonical
  `study`/`programming` (admin save previously would have 400'd on
  unknown keys, and the study-tools tab checked a key the backend
  never sends).
- Explanation modes already matched; backend also accepts
  `simple_explanation`/`step-by-step`/`example-based` aliases.
- FAQ: FE renders the threshold object `{min_students, min_asks}` and
  `student_count` (was rendering the object as a number and reading a
  non-existent `students` field).
- Teacher usage: FE reads `total_requests`/`unique_students` (backend
  now returns `unique_students`); admin usage stat cards read the
  `totals` object (requests/tokens/errors/avg latency).
- Practice answers stay `{question_id: option text}`; the backend also
  tolerates `{question_id: {answer|value|option|text: …}}`.
- Knowledge documents return `original_filename`; teacher upload
  accepts PPTX/DOCX as the backend does; course AI settings save
  preserves/adds the `enabled` toggle instead of silently resetting it.
- `.env.example` now documents `EMBEDDING_*`, `PHASE07_DAILY_QUOTA`
  and `PHASE07_PRACTICE_XP_DAILY_CAP` (the audit claimed they were
  there; they were not).
- Bug fix: `python -m app.seed` crashed on flush (Phase 06 FK target
  `course_categories` not registered); `app/seed.py` now imports all
  phase model modules. Verified: fresh `alembic upgrade head` +
  `python -m app.seed` completes.

## Honesty boundaries (verified in UI copy)

- Provider not configured is labelled in the hero, chat header, answer
  badges, study/practice generated labels and admin console. No canned
  answers, no invented citations; insufficient authorized material is
  said plainly.
- Practice is labelled "Practice — not graded" and never changes course
  marks; XP goes through the single Phase 05 ledger.
- Teachers see aggregates only; FAQ topics appear at ≥3 students or
  ≥5 asks, usage rows store no message text.
- Admin config stores non-secret fields only; posting a key is
  rejected (422) and no key is ever returned or shown.
- Code help is static structure/syntax explanation; student code is
  never executed. No mental-health diagnosis/screening; distress gets
  a supportive non-diagnostic reply with existing resources.

## Unrun / unverified

- Live LLM and live embedding API calls (no keys) — configured paths
  are verified only with mocked transports.
- Docker / PostgreSQL / pgvector / Redis (health endpoint reported
  `redis: unreachable` on SQLite; the app ran without it).
- Chrome/Chromium browser check (Firefox used; Chromium binary not
  downloaded in the VM).
- PPTX/DOCX knowledge extraction with the optional libraries installed
  (absent here, uploads land in honest `failed` status per the audit).
