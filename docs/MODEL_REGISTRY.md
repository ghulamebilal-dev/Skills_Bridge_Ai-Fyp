# Model registry — lifecycle, guards, artifacts

The registry is `model_metadata` (one row per model) + `model_versions`
(one row per version), with Phase 3 columns added by migration
`212151f151af`: `dataset_id`, `config_json`, `feature_schema_json`,
`trained_at`, `previous_version_id`, `artifact_checksum`. Transition logic
lives in `backend/app/modules/ai/registry/lifecycle.py`; the admin API is in
`backend/app/modules/ai/router.py`; the UI is `/admin/ai`.

**Current state: no genuinely trained model exists.** The seed creates four
placeholder models — `performance_prediction`, `recommender`, `irt_adaptive`,
`wellbeing_risk` — each with a single `0.0.0-not-configured` version in
`NOT_CONFIGURED` and no metrics. Metrics are only ever present for really
trained/evaluated versions.

## Lifecycle statuses

These are the exact statuses implemented in code
(`STATUSES` in `registry/lifecycle.py`): the full lifecycle
`NOT_CONFIGURED → DATASET_READY → TRAINING → TRAINED → EVALUATED →
APPROVED → DEPLOYED → RETIRED`, plus operational states `REGISTERED`,
`ARCHIVED` and `FAILED`. Dataset readiness is also tracked on
`ai_datasets.status` (`DATASET_READY`/`INVALID`).

| Status | Meaning |
|---|---|
| `NOT_CONFIGURED` | Placeholder; no training data/model wired (seed rows, newly created models). |
| `DATASET_READY` | A validated dataset is registered and ready for training. |
| `REGISTERED` | Version row created by an admin, not yet trained. |
| `TRAINING` | Training in progress (manual transition; the built-in training run is synchronous and lands directly in `EVALUATED`). |
| `TRAINED` | Artifact exists, not yet evaluated/approved. |
| `EVALUATED` | Holdout metrics recorded. The built-in training pipeline creates versions directly in this state with metrics + artifact + checksum. |
| `APPROVED` | Admin-approved for deployment (guards below). |
| `DEPLOYED` | Live: the only status that serves predictions. At most one deployed version per model — deploying demotes any other deployed version of the same model back to `APPROVED`. |
| `RETIRED` | Formerly approved/deployed version withdrawn from service. Terminal. |
| `ARCHIVED` | Withdrawn before/without deployment. Terminal: no transitions out. |
| `FAILED` | Training/evaluation failed; can return to `REGISTERED` or be `ARCHIVED`. |

Allowed transitions (`TRANSITIONS` in code; anything else → HTTP 409):

```mermaid
stateDiagram-v2
    [*] --> NOT_CONFIGURED: seed / admin creates model
    NOT_CONFIGURED --> DATASET_READY
    NOT_CONFIGURED --> REGISTERED
    DATASET_READY --> TRAINING
    REGISTERED --> DATASET_READY
    NOT_CONFIGURED --> ARCHIVED
    REGISTERED --> TRAINING
    REGISTERED --> TRAINED
    REGISTERED --> FAILED
    REGISTERED --> ARCHIVED
    TRAINING --> TRAINED
    TRAINING --> FAILED
    TRAINING --> ARCHIVED
    TRAINED --> EVALUATED
    TRAINED --> FAILED
    TRAINED --> ARCHIVED
    EVALUATED --> APPROVED
    EVALUATED --> FAILED
    EVALUATED --> ARCHIVED
    APPROVED --> DEPLOYED
    APPROVED --> RETIRED
    APPROVED --> ARCHIVED
    DEPLOYED --> APPROVED: rollback / superseded
    DEPLOYED --> RETIRED
    DEPLOYED --> ARCHIVED
    FAILED --> REGISTERED
    FAILED --> ARCHIVED
```

Moving to the current status is a no-op. Unknown statuses are rejected.

## Guards (enforced in `transition()`, not in the UI)

- **Synthetic never approves/deploys.** A version is synthetic if
  `is_synthetic` is set in its metrics or config JSON, or its linked dataset
  has `source_type = SYNTHETIC_SMOKE`. `APPROVED` and `DEPLOYED` transitions
  for synthetic versions always raise `LifecycleError` (HTTP 409):
  "synthetic-smoke models can never be approved or deployed".
- **Approval requires evaluation.** `APPROVED` is only reachable from
  `EVALUATED` and requires non-empty `metrics_json`.
- **Deployment requires artifact + checksum + inference.** `DEPLOYED` is
  only reachable from `APPROVED` and requires `artifact_uri` and
  `artifact_checksum`, plus a passing inference smoke check: the artifact is
  loaded from storage and `predict_row` must return a finite value for the
  train-mean feature vector.
- **Single deployed version.** Deploying demotes other `DEPLOYED` versions
  of the same model to `APPROVED` in the same transaction.
- Every status change via the API is audit-logged
  (`ai.model_version.status`).

Prediction serving (`GET /ai/performance/prediction`) only uses a `DEPLOYED`
`performance_prediction` version whose artifact loads successfully; otherwise
it returns `status: NOT_TRAINED`, `prediction: null` and the student's real
features — including when a trained-but-undeployed version exists (the detail
message says so).

## Artifact storage

- Artifacts are JSON files saved through the storage abstraction in the
  `ai-models` bucket (`STORAGE_DIR/ai-models/…` locally; swap S3/MinIO behind
  the same interface for multi-instance deployments). Datasets live in
  `ai-datasets`, uploaded documents in `ai-documents`.
- The linear/ridge artifact contains: `algorithm`, `alpha`, `feature_names`,
  `target`, train-split `means`/`stds`, `intercept`, `coefficients`,
  `trained_rows`, plus `is_synthetic`, `dataset_id`, `dataset_checksum`.
  Missing feature values at inference are imputed with the train mean
  (documented in `predict_row`).
- `artifact_uri` is the storage key; `artifact_checksum` is the SHA-256 of
  the exact artifact bytes. `load_artifact()` returns `None` on any read/
  parse failure, which fails the deployment inference check rather than
  serving a broken model.

## Rollback pointer

Each version trained by the built-in pipeline records `previous_version_id`
(the latest version of the same model at training time) — a lineage/rollback
pointer, exposed in the admin version payload. Rollback itself is a manual,
guarded sequence: transition the current `DEPLOYED` version back to
`APPROVED` (or `ARCHIVED`), then transition the earlier `APPROVED` version to
`DEPLOYED` (artifact/checksum/inference guards re-run). There is no automatic
rollback and no traffic splitting.

## Registering and loading a future model

1. **Create the model** (admin): `POST /api/v1/ai/admin/models`
   `{name (^[a-z0-9_-]+$), task, description}` → creates the metadata row and
   a `0.0.0-not-configured` / `NOT_CONFIGURED` version. Duplicate name → 409.
2. **Register a version**: `POST /api/v1/ai/admin/models/{model_id}/versions`
   `{version}` → `REGISTERED`. Duplicate version string for the model → 409.
   (For `performance_prediction`, prefer training via
   `POST /api/v1/ai/admin/train`, which creates the version in `EVALUATED`
   with artifact, checksum, metrics, config, feature schema and
   `previous_version_id` filled in — see `docs/DATASET_AND_TRAINING.md`.)
3. **Attach evidence**: a manually registered version has no artifact/metrics
   until a training pipeline fills them; without metrics it cannot be
   approved, and without artifact + checksum + passing inference it cannot
   be deployed. There is no artifact-upload endpoint — artifacts are produced
   by training code writing to the `ai-models` bucket and setting
   `artifact_uri`/`artifact_checksum`/`metrics_json` on the version row.
4. **Approve, then deploy**: `PATCH /api/v1/ai/admin/model-versions/{id}/status`
   `{"status": "APPROVED"}`, then `{"status": "DEPLOYED"}`.
5. **Loading at inference**: `deployed_version(db, model_name)` resolves the
   newest `DEPLOYED` version; `load_artifact(version)` reads and parses the
   JSON artifact. A new model family (e.g. scikit-learn) must implement the
   same artifact contract (`feature_names`, `means`, `stds`, `intercept`,
   `coefficients`) or extend `inference_check`/`predict_row` accordingly —
   see the swap path in `backend/requirements-ai.txt`.
6. **Retire**: transition to `ARCHIVED` (from any non-terminal state).
   Archived versions cannot transition further; register a new version
   instead of resurrecting one.

Public read: `GET /api/v1/ai/models` lists models with status labels and
per-version metrics (null until really trained). Admin read:
`GET /api/v1/ai/admin/models` adds artifact URI/checksum, dataset id,
`is_synthetic`, config, `trained_at` and `previous_version_id`.
