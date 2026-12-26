# Datasets and training — performance prediction, IRT, evaluation

Everything here is implemented in `backend/app/modules/ai/training/linear.py`,
`performance_prediction/features.py`, `adaptive_learning/irt.py`,
`evaluation/metrics.py` and `services.train_model`. **No real dataset has
been registered and no model has been genuinely trained yet** — this document
describes the ready pipeline and how to run it with real data.

## Performance-prediction dataset schema

One row = one student snapshot. The exact columns (from `FEATURES`/`TARGET`
in `training/linear.py`, asserted to match `compute_features`) are:

| Column | Type | Meaning (how the live feature is computed) |
|---|---|---|
| `assessment_attempts` | number | Count of the student's submitted assessment attempts |
| `average_percent` | number 0–100 | Mean percent across submitted attempts (null live if none; CSV rows must be numeric) |
| `enrollments` | number | Count of course enrollments |
| `lessons_completed` | number | Count of completed lessons |
| `activity_events` | number | Count of `learning_activity_events` |
| `total_xp` | number | Total XP from the gamification ledger |
| `target_percent` | number 0–100 | **Target**: the future/held-out percent to predict |

CSV format (header row required, UTF-8; `utf-8-sig` accepted):

```csv
assessment_attempts,average_percent,enrollments,lessons_completed,activity_events,total_xp,target_percent
12,71.5,3,24,86,940,74.0
4,58.0,1,6,21,260,61.5
```

(The two data rows above are format illustrations only, not real data.)

### Validation (`parse_and_validate_csv`)

- Required columns must all be present; missing columns are reported by name.
- Rows with missing/non-numeric required values are dropped and counted
  (`dropped_rows`); at least **10 valid rows** are required to register as
  trainable (`valid: true`), otherwise the dataset is stored as `INVALID`
  (API) or refused (CLI).
- Extra columns are **ignored, never used**, and reported in
  `extra_columns_ignored`. Extra columns whose names contain leakage hints
  (`future`, `target`, `next_`, `outcome`, `final_`) are additionally flagged
  in `leakage_suspect_columns` — only the documented feature columns + target
  ever enter training, which is the target-leakage guard.
- `target_percent`/`average_percent` outside 0–100 increment
  `range_warnings` (rows are kept; review them before training).
- The full report is stored in `ai_datasets.schema_json` and returned by the
  API/CLI. The CSV bytes are stored in the `ai-datasets` bucket with a
  SHA-256 `checksum`, `row_count`, `source_type` (`REAL` or
  `SYNTHETIC_SMOKE`) and `status` (`DATASET_READY`/`INVALID`).

### Split and leakage discipline

- Deterministic shuffle split, **80/20, seed 42** (`split_rows`); the same
  dataset always yields the same split. Metrics record
  `"split": "deterministic 80/20 (seed 42)"` and `train_rows`.
- Feature standardisation (means/stds) is computed from the **train split
  only** and stored in the artifact; test rows and live inference reuse those
  statistics. Missing live feature values are imputed with the train mean.
- Caveat to handle when collecting real data: rows must be snapshots taken
  *before* the target outcome is known, and the same student should not
  appear in both splits. The pipeline cannot detect either from the CSV
  alone — enforce it in your export query.

## Registering a dataset

Admin API (multipart CSV upload, ≤ `AI_MAX_DOCUMENT_MB`):

```bash
curl -X POST http://localhost:8000/api/v1/ai/admin/datasets \
  -H "Authorization: Bearer <admin_token>" \
  -F file=@cohort.csv -F name="2026 cohort export" \
  -F task=performance_prediction -F source_type=REAL -F version=1
# -> 201 {id, status: DATASET_READY|INVALID, row_count, checksum,
#         is_synthetic, validation: {...}}
```

CLI (prints the validation report; refuses invalid datasets):

```bash
cd backend
python -m app.cli dataset-register --file data.csv --name "Real cohort"
python -m app.cli dataset-register --file smoke.csv --name "Smoke" --synthetic
```

`--synthetic` marks `SYNTHETIC_SMOKE`: models trained on it can never be
approved or deployed (see `docs/MODEL_REGISTRY.md`). Only mark genuinely
synthetic data this way — and never register synthetic data as `REAL`.

## Training linear / ridge

```bash
curl -X POST http://localhost:8000/api/v1/ai/admin/train \
  -H "Authorization: Bearer <admin_token>" -H "Content-Type: application/json" \
  -d '{"dataset_id": "<id>", "algorithm": "ridge", "alpha": 1.0}'
```

- `algorithm`: `linear` (OLS, alpha forced to 0) or `ridge` (default
  `alpha` 1.0 when omitted; accepted range 0–1000). Rate-limited
  (`ai-train` bucket).
- Implementation: pure Python — standardised features, normal equations,
  Gaussian elimination with partial pivoting, intercept unpenalised. A
  singular system raises a clear error telling you to use ridge alpha > 0.
  scikit-learn is an optional extra (`backend/requirements-ai.txt`), not
  installed in the base image; see `docs/AI_ARCHITECTURE.md`.
- The dataset must be `DATASET_READY` (API) or `REGISTERED` (CLI) with a stored CSV whose checksum still matches; validation is re-run
  at training time (422 on failure).
- Result: a new `performance_prediction` model version (`v{n}`) in status
  `EVALUATED`, with the JSON artifact in the `ai-models` bucket, SHA-256
  checksum, config (`algorithm`, `alpha`, `is_synthetic`), feature schema,
  `trained_at`, `previous_version_id`, and an `ai_evaluations` row
  (`kind: regression`) carrying the metrics + validation report.
- Metrics are holdout **MAE, RMSE, R²** (plus `n`, `train_rows`,
  `is_synthetic`), computed from the 20% test split only. R² is `null` when
  the test target has zero variance. No metric is ever fabricated: untrained
  versions have `metrics: null`.

Then approve and deploy through the registry (real data only):
`PATCH /api/v1/ai/admin/model-versions/{id}/status` with `APPROVED`, then
`DEPLOYED` — deployment re-checks artifact + checksum and runs an inference
smoke check. Only then does `GET /api/v1/ai/performance/prediction` return a
number (clamped to 0–100, with the model version named); before that it
returns `NOT_TRAINED` with `prediction: null` and the student's real
features.

## Synthetic smoke training (pipeline check only)

```bash
cd backend
python -m app.cli train-smoke   # needs a seeded admin user
```

This generates 120 synthetic rows (`synthetic_smoke_rows`, seed 7, known
formula + noise), registers them as `SYNTHETIC_SMOKE` ("Synthetic smoke
(CLI)"), trains ridge (alpha 1.0) and prints the version, status and metrics
with the explicit warning that approval/deployment are blocked. Use it to
verify the end-to-end pipeline (dataset → split → fit → metrics → artifact →
registry) without real data. Its metrics describe the synthetic formula, not
student performance — never present them as model quality.

## Training with a real dataset, end to end

1. Export one row per student snapshot with exactly the schema above;
   ensure features predate the target and students don't straddle the split
   (see leakage caveat). Obtain whatever institutional consent/approval your
   deployment requires before using student data for training.
2. Register it as `REAL` via the API or CLI; check the validation report
   (dropped rows, range warnings, leakage-suspect columns).
3. Train (`ridge` is the safer default for small cohorts; compare `linear`
   if you have enough rows). Inspect holdout MAE/RMSE/R² in the response and
   in `GET /api/v1/ai/admin/evaluations`.
4. Sanity-check the artifact (coefficients, train means) via
   `GET /api/v1/ai/admin/models`; only then `APPROVED` → `DEPLOYED`.
5. Verify `GET /api/v1/ai/performance/prediction` as a student returns
   `status: DEPLOYED` with the expected version. To roll back, demote the
   deployed version to `APPROVED`/`ARCHIVED` and deploy the previous approved
   version (`previous_version_id` points at it).

## IRT calibration utility and the uncalibrated baseline

Adaptive practice (`/adaptive`, `POST /api/v1/ai/adaptive/sessions`) uses
real 1PL/2PL maths — `P(correct) = logistic(a·(θ − b))`, Fisher information
for max-information item selection, EAP theta estimation with an N(0,1)
prior — but item parameters are **uncalibrated**: seeded/existing questions
have NULL `irt_difficulty`/`irt_discrimination`, so sessions map difficulty
to b (EASY −1, MEDIUM 0, HARD 1, a = 1) and are labelled
`calibrated: false` / "Uncalibrated IRT (difficulty-based item parameters)".
Theta is then a practice-adaptation estimate, not a calibrated measurement.
A session is only labelled calibrated if **every** question in its pool has
stored parameters with a > 0.

`calibrate_items(response_matrix, min_responses=20, iterations=25)` in
`adaptive_learning/irt.py` is a guarded Rasch (1PL) calibration utility for a
real response matrix (rows = people, columns = items, `True`/`False`/`None`):
alternating EAP theta estimation and Newton updates of each item's b,
centred for identifiability, b clamped to [−4, 4]. Items with fewer than
`min_responses` responses are flagged `stable: false` with a warning. It is
**not run automatically anywhere** and there is no API endpoint for it: an
admin/researcher runs it offline on collected response data, reviews the
output, and only then writes parameters to questions. Nothing auto-calibrates
silently.

## Recommendation and retrieval evaluation utilities

Metrics are computed only from supplied judgements — never fabricated — and
stored in `ai_evaluations`:

- **Retrieval:** `POST /api/v1/ai/admin/evaluate/retrieval`
  `{queries: [{query, relevant_document_ids: [...]}], k}` runs each query
  through the real RAG search (documents visible to the admin: own + shared +
  public sample), deduplicates ranked document ids, and returns mean
  **recall@k** and **MRR** plus per-query details.
- **Recommendations:** `POST /api/v1/ai/admin/evaluate/recommendations`
  `{ranked_ids, relevant_ids, k}` computes **precision@k** and **recall@k**
  exactly from the supplied ids (simplified single-list judgement format).
- Helpers in `evaluation/metrics.py`: `precision_at_k`, `recall_at_k`,
  `reciprocal_rank`, `retrieval_report`. Empty judgements yield 0.0 / null
  means rather than invented scores.
- `GET /api/v1/ai/admin/evaluations` lists stored regression, retrieval and
  recommendation evaluations with their `is_synthetic` flags.
