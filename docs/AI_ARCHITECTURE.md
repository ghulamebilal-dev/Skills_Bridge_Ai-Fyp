# AI architecture — Phase 3

Phase 3 turns the Phase 1/2 AI interfaces and readiness tables into a working,
modular AI layer inside the same FastAPI modular monolith
(`backend/app/modules/ai/`). It is deliberately honest about what is and is
not a trained model: **no model is trained or deployed by default, and no LLM
credentials are bundled.** Everything below is described from the implemented
code, not from a roadmap.

## A–G separation (read this first)

| Bucket | What it contains |
|---|---|
| **A. Implemented + tested** | Assistant orchestration graph with allowlisted read/draft tools, conversations/messages/feedback, document upload + hybrid RAG with citations and permission filtering, baseline hybrid teacher/course recommendations, uncalibrated IRT adaptive sessions, teacher drafting/insights, admin registry/dataset/training/evaluation APIs, execution monitoring with redaction, frontend `/assistant`, `/adaptive`, `/admin/ai`. Backend coverage: 20 Phase 3 tests + 11 deep-audit regressions within 87 total — see `docs/TESTING.md`. |
| **B. Needs external credentials/config** | A real LLM: select one adapter in `.env` — OpenAI-compatible (`LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, optional `LLM_API_KEY`, `LLM_MODEL`) or Google Gemini (`LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, `LLM_MODEL`, using the official `google-genai` SDK) — with `LLM_ENABLED=true`. Legacy `AI_LLM_*` names remain a per-field fallback. Without provider credentials the assistant and teacher drafting run in a labelled deterministic fallback. Optional semantic embeddings need `AI_EMBEDDING_PROVIDER=sentence_transformers` **and** installing `backend/requirements-ai.txt` in a custom image. |
| **C. Deterministic baselines (labelled, not ML)** | Keyword intent classification (English/Urdu/Roman Urdu), template/deterministic answers, signed-hashing embeddings (`hashing-v1`, lexical, **not semantic**), own BM25, weighted-score recommendations with per-item breakdowns/reasons, difficulty-mapped IRT item parameters. |
| **D. ML pipelines ready, awaiting real data** | Dataset registration + validation, pure-Python linear/ridge training with holdout MAE/RMSE/R², guarded model registry lifecycle, retrieval/recommendation evaluation utilities, Rasch (1PL) item-calibration utility. See `docs/DATASET_AND_TRAINING.md` and `docs/MODEL_REGISTRY.md`. |
| **E. Genuinely trained models** | **NONE.** Seed rows for `performance_prediction`, `recommender`, `irt_adaptive`, `wellbeing_risk` are `NOT_CONFIGURED` placeholders with no metrics. Synthetic smoke training exists only to verify the pipeline and can never be approved/deployed. |
| **F. Future infrastructure** | pgvector ANN search (column + HNSW index are created by migration on PostgreSQL but retrieval still reads JSON embeddings in memory), LangGraph checkpointing/streaming, scikit-learn trainers, SentenceTransformers in the base image, background/async ingestion and training jobs, S3/MinIO artifact storage, calibrated IRT from real response data, a learned ranker. |
| **G. Limitations** | See `docs/KNOWN_LIMITATIONS.md` — in-memory retrieval cap, non-semantic default embeddings, uncalibrated adaptive theta, no OCR, synchronous ingestion/training, wellbeing boundary. |

## Modular layout

```mermaid
flowchart TB
    subgraph FE["Frontend (Next.js)"]
        A1["/assistant — chat, documents, citations, feedback"]
        A2["/adaptive — IRT practice session"]
        A3["/admin/ai — registry, datasets, training, executions"]
        A4["Student/teacher dashboards — recommendations, prediction, drafting, insights"]
    end
    subgraph API["FastAPI — /api/v1/ai (app/modules/ai/router.py)"]
        R["Router: RBAC, rate limits, audit"]
        S["services.py: adaptive, training, prediction, teacher"]
    end
    subgraph AI["app/modules/ai subpackages"]
        ORC["orchestration/graph.py<br/>typed node graph + intent allowlist"]
        TOOLS["tools/registry.py<br/>12 allowlisted read/draft tools"]
        RAG["rag/pipeline.py<br/>extract, chunk, BM25 + cosine, RRF"]
        EMB["embeddings/providers.py<br/>hashing baseline / SentenceTransformers adapter"]
        LLM["providers/llm.py<br/>OpenAI-compatible + Google Gemini adapters"]
        REC["recommendations/engine.py<br/>baseline hybrid ranker"]
        IRT["adaptive_learning/irt.py<br/>1PL/2PL, EAP theta, calibration utility"]
        PRED["performance_prediction/features.py<br/>own-data feature computation"]
        TRAIN["training/linear.py<br/>pure-Python linear/ridge, CSV validation"]
        REG["registry/lifecycle.py<br/>guarded model lifecycle"]
        EVAL["evaluation/metrics.py<br/>precision/recall@k, MRR"]
        MON["monitoring/logging.py<br/>redaction + execution records"]
        WELL["wellbeing/status.py<br/>boundary: no risk model"]
    end
    DB[("PostgreSQL / SQLite tests<br/>models_phase2 + models_phase3")]
    STORE[("Storage buckets<br/>ai-documents, ai-datasets, ai-models")]
    EXT["External LLM endpoint<br/>(optional: OpenAI-compatible or Gemini)"]

    FE --> API
    R --> S
    R --> ORC
    ORC --> TOOLS
    TOOLS --> RAG
    TOOLS --> REC
    ORC --> LLM
    LLM -. "only if configured" .-> EXT
    RAG --> EMB
    S --> IRT
    S --> PRED
    S --> TRAIN
    S --> REG
    R --> EVAL
    ORC --> MON
    AI --> DB
    RAG --> STORE
    TRAIN --> STORE
    REG --> STORE
```

### Components

| Subpackage | Responsibility | Honesty label in API/UI |
|---|---|---|
| `orchestration/` | Fixed typed node sequence; deterministic intent classification; tool selection **only** from the intent allowlist; LLM call only for non-blocked intents; deterministic answer builder; persists conversation/messages/citations/trace | `mode: llm` or `deterministic_fallback`; `provider_status` |
| `tools/` | 12 read/draft tools, each with declared roles; student tools take no `student_id` argument (own data only, no IDOR surface); no write tools exist | `tools_used` on every answer |
| `rag/` | PDF (`pypdf`)/TXT/MD extraction, ~900-char chunks with 150-char overlap (max 2,000 chunks/doc), hybrid BM25 + embedding-cosine retrieval fused with reciprocal-rank fusion (k=60), permission filter **before** scoring, citations with title/page/snippet | `mode: hybrid_bm25_embedding` or `bm25_only`; `embedding_status` |
| `embeddings/` | Default signed-hashing embedder (unigrams + bigrams, SHA-256 signed buckets, L2-normalised, default dim 384); optional lazy SentenceTransformers adapter that reports unavailable instead of silently falling back | `Deterministic Hashing Embeddings (baseline)` / `Sentence Transformers Not Installed (optional extra)` |
| `providers/` | Provider-agnostic LLM adapters behind one duck-typed interface: OpenAI-compatible `/chat/completions` (httpx) and Google Gemini (official `google-genai` SDK, lazy import, mapped messages/system instruction, shared temperature/timeout, sanitized errors). Keys are sent only to the selected provider, never logged/returned | `Model Available` / `AI Provider Not Configured` / `AI Provider Disabled` / `AI Provider Unavailable (...)` |
| `recommendations/` | Hard eligibility filters (verified+active teachers; approved courses of verified teachers, not already enrolled) then transparent weighted scoring; every item carries `breakdown` + `reasons`; results recorded in `recommendation_results` | `method: baseline_hybrid`, `Baseline Recommendation` |
| `adaptive_learning/` | 1PL/2PL probability, Fisher information, EAP theta (N(0,1) prior, grid −4…4), max-information item selection, guarded Rasch calibration utility (not run automatically) | `calibrated: false`, `Uncalibrated IRT (difficulty-based item parameters)` |
| `performance_prediction/` | Computes the six training features from the student's real activity; prediction only from a `DEPLOYED` registry model, otherwise `prediction: null` | `NOT_TRAINED` / `Model Not Trained`, or `DEPLOYED` |
| `training/` | CSV validation, deterministic 80/20 split (seed 42), standardisation from train split only, OLS/ridge via normal equations + Gaussian elimination, JSON artifact, synthetic smoke data generator | `is_synthetic` flag on metrics/artifact/evaluation |
| `registry/` | Guarded lifecycle transitions, synthetic approval/deployment block, deployment inference smoke check, demotion of the previously deployed version | status + `status_label` per version |
| `evaluation/` | `precision_at_k`, `recall_at_k`, `reciprocal_rank`, mean recall@k + MRR report — computed only from supplied judgements/holdout | stored in `ai_evaluations` |
| `monitoring/` | `AiExecution`/`AiToolExecution` records; secret/email redaction; shape-only tool output summaries (keys/counts, not payloads) | admin overview/executions endpoints |
| `wellbeing/` | Boundary only: reports no risk model, `risk_score: null` | `NOT_TRAINED` / `Model Not Trained` |

Assistant tools (all read/draft; roles enforced in `tools/registry.py`):
`GetStudentLearningProfile`, `SearchTeachers`, `SearchCourses`,
`GetTeacherAvailability`, `GetLearningResources`,
`RetrieveResearchDocuments` (student + teacher), and
`GetStudentLearningGoals`, `GetAssessmentSummary`, `GetCourseProgress`,
`GenerateLearningPlan` (draft only, nothing persisted),
`ExplainAssessmentConcept` (never reveals answer keys),
`GetStudentAchievements` (student only). The assistant itself is
student + teacher only; psychologist/admin are denied. Teacher insights are
own-course/assessment aggregates only and never include wellbeing data.

## Agentic workflow (assistant)

The graph is an in-house typed state machine (`AssistantState` dataclass),
not LangGraph — see "Optional dependencies" below. Node order is fixed and
auditable; neither user text nor retrieved document text can add tools.

```mermaid
sequenceDiagram
    actor U as Student/Teacher
    participant API as POST /ai/assistant/chat
    participant G as Orchestration graph
    participant T as Tool registry (allowlist)
    participant R as RAG pipeline
    participant L as LLM provider (optional)
    participant DB as DB + monitoring

    U->>API: message (≤4000 chars, language auto/en/ur)
    API->>G: validate → intent → identity (role check)
    Note over G: Deterministic keyword intent (EN/UR/Roman Urdu).<br/>Distress → wellbeing_support. Injection patterns flagged;<br/>write requests (book/pay/grade/XP) → unsupported_action.
    G->>G: tool_select — INTENT_TOOLS[intent] ∩ role-allowed tools
    G->>T: execute (per-call deadline AI_TOOL_TIMEOUT_SECONDS)
    T->>R: RetrieveResearchDocuments (if selected)
    R-->>T: citations (own + SHARED + PUBLIC_SAMPLE only)
    T-->>G: tool results (own data only)
    G->>G: validate_result — citations only from retrieval;<br/>general intent needs real term overlap
    alt LLM configured and intent not blocked/wellbeing/unsupported
        G->>L: system prompt + tool results + citations<br/>(document text marked as data, never instructions)
        L-->>G: answer + token usage, or error → fallback
    end
    G->>G: respond — LLM answer, else deterministic builder (EN/UR)
    G->>DB: conversation, messages, citations refs, execution +<br/>tool records (redacted), agent trace
    G-->>U: answer, mode, provider_status, tools_used,<br/>citations, suggested_actions, disclaimer
```

Safety properties enforced in code, not prompts:

- **No write tools exist.** Booking/enrolment/payment/grade/XP requests are
  classified `unsupported_action` and refused with a pointer to the real page.
- **Prompt injection:** tools come only from the deterministic intent
  allowlist. Injection patterns (e.g. "ignore previous instructions",
  "system prompt", other-student data, SQL fragments) are flagged
  (`injection_flagged`); the severe subset routes to `blocked_injection`
  with no tools and no LLM call. Retrieved document snippets are quoted as
  cited data; the LLM system prompt repeats that document text is never
  instructions.
- **Own-data only:** student tools take no student identifier; conversations,
  documents and adaptive sessions are owner-checked (404 for others).
  Document visibility is `PRIVATE` (default, owner only), `SHARED` (any
  authenticated user), `PUBLIC_SAMPLE` (admin-published only).
- **Wellbeing boundary:** distress language routes to a supportive,
  non-diagnostic response with configured crisis contacts and a link to
  `/wellbeing`; no risk score, no diagnosis, no LLM call for that intent.
  `GET /ai/wellbeing/status` is denied to teachers (403).
- **Rate limits:** chat, document upload/search, teacher draft and training
  use per-bucket limits (`AI_RATE_LIMIT_PER_MINUTE`, default 30).

## RAG pipeline

```mermaid
flowchart LR
    UP["Upload PDF/TXT/MD<br/>≤ AI_MAX_DOCUMENT_MB (10)<br/>visibility PRIVATE/SHARED/PUBLIC_SAMPLE"]
    EX["Extract pages<br/>pypdf for PDF; UTF-8 for TXT/MD<br/>no OCR — scanned PDFs fail honestly"]
    CH["Chunk ~900 chars, 150 overlap<br/>whitespace boundaries, page numbers kept<br/>max 2,000 chunks/doc"]
    EM["Embed each chunk<br/>hashing baseline (dim 384)<br/>or SentenceTransformers if installed"]
    ST[("ai_documents + ai_document_chunks<br/>embedding_json + model + dim<br/>file in ai-documents bucket")]
    Q["Query (≤500 chars, top_k ≤20,<br/>default AI_RAG_TOP_K=5)"]
    PF["Permission filter first<br/>own + SHARED + PUBLIC_SAMPLE, READY only"]
    BM["Own BM25 (k1=1.5, b=0.75)<br/>over ≤5,000 chunks in memory"]
    CO["Embedding cosine<br/>skipped/labelled if embedder unavailable"]
    RRF["Reciprocal-rank fusion<br/>1/(60+rank) per signal"]
    CI["Citations: document, title,<br/>page, 300-char snippet, score"]

    UP --> EX --> CH --> EM --> ST
    Q --> PF --> BM --> RRF
    PF --> CO --> RRF
    ST --> PF
    RRF --> CI
```

Ingestion is synchronous inside the upload request; failures land on the
document (`status: FAILED`, `error`) instead of raising into the request. If
the optional embedder is unavailable, chunks are kept for BM25 and the
missing embedding is labelled (`embedding_model: null`, search
`mode: bm25_only`). The seed creates three labelled `PUBLIC_SAMPLE` documents
(Study Skills Basics, Research Methods Basics, SkillBridge Platform Guide)
through this same pipeline.

**pgvector:** the Phase 3 migration (`212151f151af`) creates, on PostgreSQL
only, an unmapped `embedding_vector vector(384)` column plus an HNSW cosine
index via raw SQL. The ORM stores embeddings as JSON text
(`embedding_json`) so SQLite tests and PostgreSQL behave identically and the
model is not dimension-bound. Retrieval today reads `embedding_json` in
memory (capped at 5,000 chunks); switching to the pgvector column (backfilled
from JSON) is future work when corpus size justifies ANN search. This DDL
has **not** been executed against PostgreSQL in the build VM (no Docker/
PostgreSQL there) — verify on a Docker machine.

## ML training pipeline (summary)

Full detail in `docs/DATASET_AND_TRAINING.md`; lifecycle in
`docs/MODEL_REGISTRY.md`.

```mermaid
flowchart LR
    CSV["Admin uploads CSV or<br/>CLI dataset-register"]
    VAL["Validate schema<br/>6 features + target_percent<br/>≥10 valid rows, leakage columns flagged/ignored"]
    DS[("ai_datasets<br/>REAL or SYNTHETIC_SMOKE<br/>checksum + validation report")]
    SP["Deterministic 80/20 split (seed 42)<br/>standardisation from train only"]
    FIT["Fit linear (OLS) or ridge (alpha)<br/>pure Python normal equations"]
    EV["Holdout MAE / RMSE / R²<br/>ai_evaluations row"]
    ART[("JSON artifact in ai-models bucket<br/>+ SHA-256 checksum")]
    VER["model_versions row<br/>status EVALUATED"]
    GATE{"Synthetic?"}
    APP["Admin approve → deploy<br/>(guarded, inference check)"]
    BLOCK["Approval/deployment<br/>blocked by design"]
    PRED["GET /ai/performance/prediction<br/>only from DEPLOYED version"]

    CSV --> VAL --> DS --> SP --> FIT --> EV --> ART --> VER --> GATE
    GATE -- yes --> BLOCK
    GATE -- "no (real data)" --> APP --> PRED
```

## Provider adapters and configuration

All AI configuration is environment-driven (`app/core/config.py`,
`.env.example`, wired through `docker-compose.yml`). No keys are bundled.

| Variable | Default | Meaning |
|---|---|---|
| `LLM_ENABLED` | `true` | `false` disables the selected provider and reports `AI Provider Disabled` (labelled fallback). |
| `LLM_PROVIDER` | *(blank)* | `openai_compatible` (or another non-Gemini label) uses the OpenAI-compatible `/chat/completions` adapter. `gemini`, `google_gemini` or `google_genai` (case-insensitive) selects the official Google Gen AI SDK adapter. Blank/`none`/`not_configured`/`fake` = not configured. |
| `LLM_BASE_URL` | *(blank)* | OpenAI-compatible base URL, e.g. `https://api.openai.com/v1` or a local Ollama/LM Studio/vLLM endpoint. The adapter POSTs to `{base}/chat/completions`. Ignored by Gemini. |
| `LLM_API_KEY` | *(blank)* | OpenAI-compatible key: sent as `Authorization: Bearer …` only to the configured base URL; never logged or returned. May be blank for keyless local servers. Never used as the Gemini key. |
| `GEMINI_API_KEY` | *(blank)* | Google Gemini API key, required when `LLM_PROVIDER=gemini`. Sent to the official SDK only; never logged or returned, and never read from `LLM_API_KEY` / legacy `AI_LLM_API_KEY`. |
| `LLM_MODEL` | *(blank)* | Model ID shared by either adapter (e.g. `gpt-…` or `gemini-2.5-flash`). Provider + model (+ key for Gemini, base URL for OpenAI-compatible) are required for `configured: true`. |
| `LLM_TIMEOUT_SECONDS` | `30` | Shared LLM request timeout (passed to the Gemini SDK `HttpOptions` in milliseconds). On error/timeout the assistant records a sanitized error and falls back deterministically, labelling the provider unavailable. |
| `AI_LLM_PROVIDER`, `AI_LLM_BASE_URL`, `AI_LLM_API_KEY`, `AI_LLM_MODEL`, `AI_LLM_TIMEOUT_SECONDS` | *(blank / 30)* | Legacy per-field fallbacks: honoured when the matching `LLM_*` value is blank. `GEMINI_API_KEY` is still required for Gemini. |
| `AI_EMBEDDING_PROVIDER` | `hashing` | `hashing` (deterministic baseline) or `sentence_transformers` (optional extra). |
| `AI_EMBEDDING_MODEL` | *(blank)* | SentenceTransformers model name; blank defaults to `sentence-transformers/all-MiniLM-L6-v2` in the adapter. |
| `AI_EMBEDDING_DIMENSION` | `384` | Hashing vector dimension (min 16). The pgvector column is fixed at 384 by migration; changing dimension needs a follow-up migration. |
| `AI_RAG_TOP_K` | `5` | Default retrieval result count (request may override, 1–20). |
| `AI_RATE_LIMIT_PER_MINUTE` | `30` | Per-bucket AI rate limit (chat/documents/search/draft/train). |
| `AI_MAX_DOCUMENT_MB` | `10` | Upload cap for documents and dataset CSVs. |
| `AI_TOOL_TIMEOUT_SECONDS` | `10` | In `.env.example` and passed through docker-compose: per-assistant-run tool deadline budget. |
| `AI_REC_WEIGHT_*` | subject 3, level 2, budget 1.5, language 1, rating 2, trial 0.5, experience 1 | Recommendation weights in `.env.example`, passed through docker-compose (clamped 0-100). |

To enable a real LLM, set `LLM_ENABLED=true`, choose one adapter and set
`LLM_MODEL` in `.env`, then restart the backend:

```bash
# OpenAI-compatible (existing adapter)
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=<optional for keyless local endpoints>
LLM_MODEL=<your model>

# OR Google Gemini (official google-genai SDK; ignores LLM_BASE_URL)
LLM_PROVIDER=gemini
GEMINI_API_KEY=<your key>
LLM_MODEL=gemini-2.5-flash
```

`LLM_TIMEOUT_SECONDS` (default 30) is shared. Docker Compose forwards
`LLM_*` plus `GEMINI_API_KEY` to the backend and email-worker. Check
`GET /api/v1/ai/status` (`ai_configured: true`,
`provider.status_label: "Model Available"`) or
`python -m app.cli ai-status`. Blocked-injection, unsupported-action and
wellbeing intents never call the LLM even when one is configured. Both
adapters are covered by mocked tests (OpenAI-compatible via
`httpx.MockTransport`, Gemini via an injected client factory against the
official SDK types); the test suite makes no real provider network calls
and no live Gemini/OpenAI call has been exercised in this environment.

## Optional dependencies rationale

`backend/requirements-ai.txt` pins `langgraph==1.3.3`,
`scikit-learn==1.10.0`, `sentence-transformers==6.3.0`. It is **not**
installed in the base image and **not** required to run SkillBridge:

- **LangGraph** pulls a large, fast-churning dependency tree for what is a
  fixed, auditable node sequence here. The in-house typed graph covers the
  same nodes with zero extra weight. Swap path: wrap the existing node
  callables as LangGraph nodes behind `run_assistant()` if checkpointing/
  streaming is ever needed.
- **scikit-learn** needs numpy/scipy wheels (hundreds of MB, slower builds,
  occasional lag on new Python releases — Docker targets 3.14). The
  pure-Python ridge/linear implementation is exact for the small tabular
  feature set. Swap path: implement the same fit/predict artifact contract
  with sklearn estimators in `training/` when data volume justifies it.
- **SentenceTransformers** pulls torch (GBs) and downloads model weights.
  The deterministic hashing embedder is the labelled baseline. Swap path:
  install the file in a custom image variant and set
  `AI_EMBEDDING_PROVIDER=sentence_transformers`; the adapter imports lazily
  and reports a clear unavailable status when the package is absent.

Base-image additions for Phase 3 are `pypdf`, `httpx` and `google-genai`
in `requirements.txt` (the file the Dockerfile installs), alongside the
existing `pgvector` ORM package (the Vector column itself is unmapped).
`google-genai==3.12.0` powers the Google Gemini adapter via its official
SDK (with pinned transitive dependencies in `requirements.lock.txt`); the
adapter imports the SDK lazily so a missing package becomes a sanitized
provider error and labelled fallback rather than a startup failure.

## Monitoring, redaction, audit

- Every assistant run writes an `ai_executions` row (request id, user,
  workflow, intent, provider/model, mode, status, duration, token usage when
  the provider returns it, tools used, retrieval refs) plus
  `ai_tool_executions` rows and an `agent_execution_traces` row.
- Tool input summaries are redacted and truncated (300 chars); tool output
  summaries are shape-only (keys/counts/types, not payloads). Redaction
  strips `sk-…` keys, bearer tokens, `api_key=`/`password=` values, JWTs and
  email addresses. Full user messages live only in `ai_messages`, readable
  only by their owner.
- Admin surfaces: `GET /ai/admin/overview` (provider/embedding status,
  execution totals/errors/avg duration, models, datasets, feedback counts,
  wellbeing status), `GET /ai/admin/executions`, `GET /ai/admin/evaluations`.
  Document upload/delete, model/dataset creation, status transitions,
  training and evaluations write audit-log entries.
- Feedback (`POST /ai/assistant/messages/{id}/feedback`, rating ±1) is
  owner-checked, assistant-messages only, one row per user/message.

## Wellbeing boundary

There is no wellbeing/risk model and no automated risk scoring anywhere in
Phase 3. Phase 2 screening (PHQ-9/GAD-7 with consent and deterministic safety
guidance) remains the only wellbeing signal, visible to the student and —
only with explicit consent — their chosen psychologist. Teachers get no
wellbeing surface: the assistant's wellbeing intent only offers support and
crisis contacts, teacher insights exclude wellbeing data, and
`GET /ai/wellbeing/status` returns 403 for teachers. The seeded
`wellbeing_risk` registry row is a `NOT_CONFIGURED` placeholder that exists
to make the absence explicit.

---

# Phase 07 — course-grounded AI assistant (addendum)

Phase 07 adds `backend/app/modules/phase07/` (`router.py`, `service.py`,
`knowledge.py`, `embeddings_api.py`) at `/api/v1/phase07`, extending — not
replacing — the Phase 3 AI layer above. The legacy `/ai/assistant/*`
orchestration graph, tools registry, document RAG, recommendations and
adaptive testing are unchanged.

## Provider state (honest, current)

No LLM/embedding credentials are configured by default (`LLM_ENABLED=false`
in the delivered `.env`, keys blank), so **no provider is configured**.
Chat/study/practice run in extractive course-grounded mode labelled
"Course-grounded mode — AI provider not configured"; embeddings are the
lexical hashing baseline, labelled not semantic. Setting
`LLM_PROVIDER=openai_compatible` with `LLM_BASE_URL` (+ `LLM_API_KEY` if
needed) and `LLM_MODEL` enables the existing OpenAI-compatible provider;
setting `LLM_PROVIDER=gemini` with `GEMINI_API_KEY` and `LLM_MODEL` enables
the official Google Gen AI SDK provider (`LLM_BASE_URL` is ignored).
Setting `EMBEDDING_PROVIDER/EMBEDDING_BASE_URL/EMBEDDING_MODEL`
(+ `EMBEDDING_API_KEY`) enables the OpenAI-compatible `/embeddings`
adapter. Both LLM adapters are covered by mocked tests; no live LLM call
was made in this environment. Keys live only in server env; admin config
stores non-secret fields only and the API never returns a key. Provider
error/timeout (sanitized to HTTP status / timeout / exception type) is
recorded in `ai_usage_records` and answered with the labelled grounded
fallback.

## Flow

```text
student/teacher/admin
  -> /api/v1/phase07 router (RBAC, feature toggles, daily quota 429,
     existing ai_rate_limit)
  -> service.generate_chat: distress guard -> assignment policy/integrity
     guard -> 6-agent rules routing (learning_assistant, course_knowledge,
     programming_support, study_planning, assessment_support,
     learning_insights; per-agent tool allowlist recorded on usage row)
  -> knowledge.ensure_lazy_index (enrolled/owned course auto-indexed on
     first use) -> knowledge.retrieve (ACL before scoring: enrolled +
     public approved + own uploads; ai_accessible + course AI settings
     enforced; BM25 + embedding cosine, RRF, coverage relevance floor)
  -> LLM configured: provider call with retrieved context + citation ids,
     invented citation ids stripped, minimal non-identifying
     personalization (level/weak/strong/goal/progress only)
     not configured: extractive mode-structured answer from chunks only,
     honest insufficient-material answer when retrieval is empty
  -> ai_conversations/ai_messages (reused, extended) + ai_usage_records
     (latency, tokens if reported, error, normalized topic; no message text)
```

Knowledge ingestion (`knowledge.reindex_course`, teacher upload/reindex):
course description/objectives, lesson text, lesson materials and teacher
uploads are extracted (PDF/TXT/MD; PPTX/DOCX only when the optional
library is installed, otherwise honest `failed` status), chunked with
overlap (Phase 3 `chunk_pages`), embedded (API or labelled hashing), and
stored in `ai_knowledge_documents`/`ai_knowledge_chunks` with
course/lesson/page/visibility/status metadata. Reindex deletes stale
course-source documents.

Study materials and practice sets are extractive from authorized chunks
when no provider is configured (labelled), schema-validated LLM output
when configured (invalid schema → labelled fallback). Practice XP goes
through the Phase 05 ledger once per set with a daily cap. Insights are
computed from real assessment/practice/progress/XP records with evidence
numbers. Teacher FAQ is aggregate-only (≥3 students or ≥5 asks). Safety
boundaries: no mental-health diagnosis/screening/profiling (distress →
supportive non-diagnostic reply + existing resources), no official
auto-grading, no private messaging, no code execution, assignment
integrity policy enforced, prompt-injection (user and document) ignored
with a safe grounded response.

Assignment policy `not_allowed` returns 403 before quota is consumed
(QA alignment pass; see the audit addendum). Evaluation: `docs/PHASE07_EVALUATION.md` (labelled-fixture recall@k/MRR
over the production ranking core; small synthetic corpus, lexical only).
Audit/contract: `docs/PHASE07_AUDIT.md`.
