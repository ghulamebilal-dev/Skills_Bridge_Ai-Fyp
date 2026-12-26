# Recommendation Architecture — Phase 04

Hybrid recommendation engine + personalized learning path. **No trained ML
model is used or claimed.** Ranking is transparent weighted scoring over
content similarity, collaborative signals, skill-gap relevance, goal
alignment, budget compatibility and availability compatibility, with a
per-item score breakdown and human-readable reasons.

## Services (`backend/app/modules/phase04/`)

| Module | Responsibility |
|---|---|
| `profile_analysis.py` | Structured student learning profile from Phase 03 onboarding/preferences + latest adaptive assessment (theta, level, category strong/intermediate/weak) + Phase 02 profile; completeness %, content hash, persisted snapshot (`student_learning_profiles`), version bumps only when the hash changes. Auto-refresh is a hash-check on every read/generate, so assessment/preference changes are picked up without hooks in Phase 03 code. |
| `embeddings.py` | Wraps the existing embedding provider (`app/modules/ai/embeddings/providers.py`). Default is **hashing embeddings (lexical-semantic approximation, not a trained semantic model)** — deterministic signed hashing, labelled as such in the API methodology block and UI. Set `AI_EMBEDDING_PROVIDER=sentence_transformers` (+ optional `backend/requirements-ai.txt`) to plug in a real semantic model; if configured but not installed, the fallback is labelled, never silently claimed as a transformer. |
| `content_based.py` | Cosine similarity between the student profile text (interests, goals, skills, weak areas, research domains) and item text (teacher expertise/subjects, course description/topics, mentor specialization). |
| `collaborative.py` | User-based CF over **real interaction signals only**: enrolments, favourites, reviews ≥ 4, mentorship requests, Phase 04 saved/feedback and `interaction_signals`. No interaction history is fabricated or seeded. Cosine user similarity; candidate score is the similarity-weighted signal of similar students. |
| `rules.py` | Eligibility + rule components: verified-only teachers/mentors, approved courses from verified teachers, not-already-enrolled, budget caps (FREE=0, LOW ≤ PKR 2,000/hr or 10,000/course, MEDIUM ≤ 4,000/25,000, PREMIUM uncapped; hard-exclude above cap × `PHASE04_BUDGET_HARD_EXCLUDE_MULTIPLIER`, default 3.0), mode match, availability day/time overlap, skill-gap keyword coverage, goal alignment. |
| `hybrid.py` | Normalized configurable weights, CF density scaling, budget gate, feedback adjustment, final 0–100 match score + breakdown. |
| `explanations.py` | 2–4 reasons per item generated from the actual scoring components (interest, weak area, budget, goal, research, availability, level). No sensitive profile fields are exposed. |
| `learning_path.py` | Goal templates for all 8 Phase 03 goals, personalization (skip demonstrated proficiency, weak-area remediation), duration math, milestone status/progress, Markdown download. |
| `catalog.py` | Provider layer: `CatalogProvider` protocol + `InternalCatalogProvider` (sample-catalog table) merged with real teacher/course/mentor records in `build_candidates`. External providers can implement the same protocol later; none is invented now. |
| `service.py` | Orchestration: profile refresh, candidate build, CF signals, ranking, feedback suppression, alternatives mode, persisted runs/records, cache reuse. |
| `evaluation.py` | Offline simulated evaluation (see `RECOMMENDATION_EVALUATION.md`). |
| `router.py` | `/api/v1/phase04/*`, student-only (other roles 403, cross-student 404), audit-logged regenerate/feedback/path generation, regenerate rate limit (429 within 2 s, alternatives exempt). |

## Weights and scoring

Default weights (env `PHASE04_WEIGHT_*`, normalized to sum 1):

- content similarity 0.30
- collaborative 0.15
- skill-gap relevance 0.20
- goal alignment 0.15
- budget compatibility 0.10
- availability compatibility 0.10

Each component is 0..1. **CF sparsity handling:** the collaborative weight is
scaled by signal density `min(1, (signal_users − 1) / 10)`; the unused share
is redistributed to content. A cold-start student therefore gets
content 0.45 / collaborative 0.00 and the UI shows the effective weights.
A documented generic beginner prior text is used for content similarity when
the profile is empty, instead of a zero vector.

**Budget gate:** paid items for a FREE-budget student are multiplied by 0.5
and items above 2× cap by 0.75, on top of the budget component's decay, so
content strength alone cannot put unaffordable items at the top. The gate
value is stored in the breakdown (`budget_gate`).

**Feedback adjustment (points):** LIKE / RELEVANT / SAVE +5 each, capped +10;
DISLIKE −15 and −5 for items sharing topics with a disliked item;
NOT_INTERESTED excludes the item from future lists (detail/saved views still
show it with its feedback state). Request-alternatives regenerates excluding
the previous run's top 3 per kind.

**Match score honesty:** the 0–100 score is a normalized ranking score for
comparing options. It is **not** a success probability, and the UI says so
wherever the breakdown is shown.

## Catalog honesty

Real records rank first-class: verified teachers, verified mentors, approved
teacher courses. Because the real course catalog is thin, a clearly labelled
**SkillBridge Sample Catalog** (24 items, `provider='SkillBridge Sample
Catalog'`, `is_sample=true`, "Sample catalog" badge in UI, no external
enrolment link) demonstrates course/resource recommendation across subjects,
levels and free/paid prices. No external providers (e.g. Coursera), prices or
ratings were invented; ratings render only when real reviews exist, otherwise
"No ratings yet". Demo teachers/mentor are seed-labelled demo accounts.

## Caching and persistence

Recommendation runs are persisted (`recommendation_runs` +
`recommendation_records` with score, breakdown JSON, reasons, rank, profile
version). Auto-generation reuses a cached run for up to 1 hour when the
profile hash and feedback state are unchanged; explicit regenerate,
alternatives, profile changes and feedback bust the cache. Generation on
seeded data measured ~37 ms (asserted < 2,000 ms in tests).

## Learning path generator

Structured templates per goal (topic, description, category, prerequisites,
priority, estimated hours, keywords). Personalization:

- Milestone marked SKIPPED with reason when the assessment category is
  ≥ 70% or the onboarding skill is Advanced ("already demonstrated
  proficiency") — beginner topics are not re-recommended unnecessarily.
- Weak assessment categories insert a remediation milestone early; topics
  targeting weak areas are annotated.
- Estimated weeks = ceil(remaining hours / weekly hours, default 6);
  weekly target comes from Phase 03 preferences.
- Milestones link matching catalog resources; status updates
  (PENDING/IN_PROGRESS/COMPLETED/SKIPPED) recompute progress; regenerate
  creates a new version and archives the old path; Download Plan returns a
  real generated Markdown file.

## Future training pipeline (not trained now)

No model is trained in Phase 04. To train a learned ranker later:

1. **Data:** export anonymized interaction signals (enrolments, completions,
   saves, feedback, ratings) with student/item features; minimum viable
   dataset is thousands of interactions across hundreds of students — current
   demo data is far below that, which is exactly why CF is density-scaled.
2. **Features:** the six hybrid components + item/student categoricals;
   labels from positive interactions with time-based train/test split.
3. **Model:** gradient-boosted ranker or matrix factorization behind the
   existing Ranker-style interface; evaluate with the same offline metrics
   (Precision@K, Recall@K, NDCG@K, coverage, diversity) on held-out data
   before any claim.
4. **Embeddings:** switch `AI_EMBEDDING_PROVIDER` to sentence-transformers
   and re-run evaluation; fine-tuning needs labelled text pairs.
5. **Guardrails:** keep explanations (feature contributions), verified-only
   eligibility, budget gate and feedback suppression as post-ranking rules.
