# Phase 07 audit — AI assistant backend

Scope: `backend/app/modules/phase07/` + `backend/app/db/models_phase07.py`,
migration `f7a8b9c0d1e2` (from Phase 06 head `e6f7a8b9c0d1`), router
registered in `app/main.py` at `/api/v1/phase07` (26 paths, 34 operations).
Frontend and README are the sibling child's work; not touched here.
No Phase 8. Phase 1–6 behaviour preserved (full pytest run reported with
the delivery).

## Provider state (honest)

- **No LLM or embedding env vars are set and there is no `backend/.env`.**
  The LLM provider is **not configured**: chat/study/practice run in the
  labelled extractive fallback, `mode_label` =
  "Course-grounded mode — AI provider not configured". No canned topic
  answers, no invented citations; insufficient authorized material is said
  plainly with zero citations.
- Embeddings likewise unconfigured: deterministic signed-hashing baseline,
  labelled "Lexical hashing embeddings (baseline, not semantic)".
- Configured paths are real and mock-tested (httpx `MockTransport`):
  OpenAI-compatible `LLM_*` chat (existing Phase 3 provider, reused) and
  OpenAI-compatible `EMBEDDING_*` `/embeddings` adapter (new). Provider
  error/timeout records a usage error row and falls back to the labelled
  grounded answer — never a fake model reply.
- `.env.example` documents `LLM_*` (already present) and new
  `EMBEDDING_*`, `PHASE07_DAILY_QUOTA`, `PHASE07_PRACTICE_XP_DAILY_CAP`
  with no values/keys.

## Audit of existing AI (what was reused vs extended)

| Existing piece | Decision |
|---|---|
| `ai/providers/llm.py` OpenAI-compatible provider (`LLM_*`, legacy `AI_LLM_*`) | **Reused as-is.** Phase 07 calls `complete()` with admin temperature/max_tokens; status derived from `configured`. |
| `ai/rag/pipeline.py` BM25, `chunk_pages` (overlap), `extract_pages` (PDF/TXT/MD) | **Reused.** Ranking core extended in `phase07/knowledge.py:rank_chunks` (light stemming, coverage relevance floor, RRF) and shared with the evaluation script. |
| `ai/embeddings/providers.py` hashing embedder + cosine | **Reused** as labelled lexical fallback; new `phase07/embeddings_api.py` adds the env embedding-API adapter. Vector spaces never mixed (model+dim checked). |
| `ai/orchestration/graph.py` intent/injection/distress/language detection | **Partially reused**: `detect_language` imported; Phase 07 has its own 6-agent rules router + injection/distress guards tuned to course scope (legacy graph untouched, its `/ai/assistant/*` API unchanged). |
| `ai/tools/registry.py` allowlisted tools | Legacy registry untouched; Phase 07 agents each have an explicit allowlist (`ALLOWLISTED_TOOLS`) recorded on every usage row. No write tools, no code execution tool exists. |
| `ai_documents`/`ai_document_chunks` (Phase 3) | **Not reused for course knowledge**: no course/lesson/visibility/ai_accessible metadata and owner/shared ACL cannot express enrolled-course ACL. New `ai_knowledge_documents`/`ai_knowledge_chunks` with course/lesson/page/visibility/status + embedding JSON. Legacy document RAG unchanged. |
| `ai_conversations`/`ai_messages`/`ai_feedback` | **Reused and extended** (migration adds `course_id`, `source='legacy'|'phase07'` to conversations; `agent`, `provider_mode`, `mode_label`, `followups_json`, `request_json` to messages). One conversation store; legacy rows keep `source='legacy'` and never appear in Phase 07 lists. Feedback reuses `ai_feedback`. |
| Phase 06 LMS models/services | Courses are `teacher_services`; lessons via modules; materials read from private storage; assignments from `assignments`; enrolment ACL via `enrollments` (ACTIVE/COMPLETED only); owner checks reuse `phase06.common`. |
| Phase 05 XP | Practice XP through `phase05.xp.award` on the single ledger, idempotency key `phase07-practice:{set_id}` (once per set), daily cap `PHASE07_PRACTICE_XP_DAILY_CAP` (default 50), 2 XP per correct answer. |
| Auth/RBAC, audit, storage, rate limit | `require_roles`, `core.audit.audit`, `core.storage` (new `ai-knowledge` bucket), existing `ai_rate_limit` dependency on generation endpoints. |

## New tables (migration `f7a8b9c0d1e2`)

`ai_knowledge_documents`, `ai_knowledge_chunks` (embedding JSON + metadata
course/lesson/page/visibility/status), `ai_study_materials`,
`ai_practice_sets`, `ai_practice_questions`, `ai_practice_attempts`,
`ai_usage_records` (agent/feature/latency/tokens/error/topic — **no message
text**), `ai_config` singleton (non-secret only), `course_ai_settings`,
`assignment_ai_policies`. Indexes/constraints mirror the ORM. Tested:
upgrade from `e6f7a8b9c0d1` with legacy conversation/message rows →
downgrade → re-upgrade, legacy rows preserved.

## Behaviour guarantees

- **ACL before scoring**: enrolled courses + public approved + own uploads
  only; `ai_accessible=false` and AI-disabled courses excluded for
  non-owners. Two-student ACL test included.
- **Ingestion**: course description/objectives + lesson text + materials
  (PDF/TXT/MD extracted; PPTX/DOCX only if `python-pptx`/`python-docx`
  present — neither is in `requirements.txt`, so uploads land in honest
  `failed` status with the reason) + teacher uploads. Reindex removes
  stale course-source documents. **Lazy auto-index**: an enrolled/owned
  course with no indexed chunks is indexed on first chat/study/practice
  use, so seeded demo content answers with citations without a manual
  step; teachers can also `reindex-course` explicitly.
- **Chat**: 6 agents routed by rules (LLM classification not used; routing
  is deterministic and recorded). LLM path sends retrieved context with
  citation ids and strips invented `[cite:…]` ids; returned citations are
  exactly retrieved chunks. Personalization to a provider is minimal
  (level, weak/strong, goal, course progress — no name/email/id, no
  mental-health data; verified in mock test payload).
- **Safety**: user + document prompt-injection detection (documents are
  untrusted data, quoted only); distress → brief supportive
  non-diagnostic reply + existing crisis contacts, no
  screening/diagnosis/profiling; assignment policy
  (`allowed|concepts_only|not_allowed`, default `concepts_only`) enforced,
  complete submittable work refused with integrity explanation + guidance
  offer, never submits, no answer keys; programming help is static
  structure/syntax hints, **never executes code**; no official
  auto-grading (practice grading is self-practice only); no private
  messaging.
- **Roman Urdu**: detected; LLM prompt asks for Roman Urdu reply; fallback
  adds an honest note and quotes course text as written.
- **Study/practice fallback** is extractive from authorized chunks
  (key-sentence summary/notes/outline/terminology/revision plan,
  flashcards, cloze/MCQ with same-course distractors), labelled
  "Generated from your course material (extractive) — AI provider not
  configured". LLM study/practice is schema-validated; invalid schema
  falls back labelled. Practice generate returns **no answers**;
  insufficient material → 400 rather than invented questions.
- **Insights** computed from real assessment attempts/responses, practice
  attempts, lesson progress and XP, each with evidence numbers.
- **Teacher FAQ** aggregates only: topic shown at ≥3 distinct students or
  ≥5 asks; usage rows store a normalized topic label, never message text;
  no individual conversations exposed.
- **Admin config** is non-secret (posting `api_key` → 422), feature
  toggles enforced (403), per-user daily quota enforced (429) on
  chat/study/practice/insights; every request writes a usage record
  (latency, tokens when provider reports them, error).

## Contract notes / deviations

- Implemented exactly as specified: 34 operations under `/api/v1/phase07`.
- `GET /teacher/courses/{id}/faq` returns
  `threshold: {"min_students": 3, "min_asks": 5}` (the contract did not
  fix the threshold type).
- `GET /teacher/courses/{id}/usage` aggregates shape:
  `{total_requests, total_tokens, errors, by_agent:[{agent,count}],
  by_day:[{date,count}]}` (contract said "aggregates").
- Teacher knowledge list includes course-source documents (description/
  lessons/materials) as well as teacher uploads, distinguished by
  `source_type`.
- Chat/study/practice/insights/context allow STUDENT, TEACHER and ADMIN
  (teacher sees own courses); psychologist/researcher roles get 403.
- Study generation with insufficient material returns 200 with an honest
  "Insufficient material" document (saved), while practice generation
  returns 400 (no questions can be formed honestly).
- Regenerate rewrites the assistant message in place from its stored
  request; feedback is stored in the existing `ai_feedback` table.

## QA/integration addendum (2026-12-23)

Frontend/backend contract alignment, full QA and packaging were done in
a separate pass; exact counts and workflow evidence are in
`docs/PHASE07_TEST_REPORT.md` (pytest 236 passed, smoke 33/33,
screenshots in `docs/screenshots/phase07/`). Contract changes from that
pass, all backward-compatible:

- Canonical values are what the frontend sends; the router also accepts
  legacy aliases and stores/returns canonical: study
  `study_notes→notes`, `mind_map_outline→outline`; practice difficulty
  `easy|medium|hard→beginner|intermediate|advanced`; assignment policy
  `guidance_only→concepts_only`; admin features
  `study_tools→study`, `code_help→programming`; admin quota
  `daily_limit` accepted for `daily_quota` (both returned); chat mode
  `simple_explanation|step-by-step|example-based` aliases. Practice
  answers accept `{qid: option text}` and `{qid: {answer: text}}`.
- Assignment policy `not_allowed` on chat/regenerate now returns **403**
  before quota is consumed (previously a refusal returned as assistant
  content); the UI surfaces it as the assignment-policy message.
  `concepts_only` complete-work refusal remains in-conversation
  integrity guidance.
- Teacher usage also returns `unique_students`; knowledge documents
  return `original_filename`.
- `.env.example` gained the `EMBEDDING_*` / `PHASE07_*` block this
  audit originally claimed was present.
- `python -m app.seed` was crashing (unregistered Phase 06 FK target);
  `app/seed.py` now imports all phase model modules.
