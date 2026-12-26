"""Model registry lifecycle with guarded transitions.

NOT_CONFIGURED -> DATASET_READY -> TRAINING -> TRAINED -> EVALUATED ->
APPROVED -> DEPLOYED -> RETIRED (REGISTERED/ARCHIVED/FAILED are
additional operational states; ARCHIVED from most states).
Guards: APPROVED needs EVALUATED + metrics + non-synthetic; DEPLOYED needs
APPROVED + artifact + checksum + a passing inference smoke check +
non-synthetic. Synthetic-smoke models can NEVER be approved or deployed.
"""
import hashlib
import json
import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.storage import get_storage
from app.db.models_phase2 import ModelMetadata, ModelVersion
from app.db.models_phase3 import AiDataset
from app.modules.ai.training.linear import predict_row

STATUSES = ["NOT_CONFIGURED", "DATASET_READY", "REGISTERED", "TRAINING",
            "TRAINED", "EVALUATED", "APPROVED", "DEPLOYED", "RETIRED",
            "ARCHIVED", "FAILED"]
STATUS_LABELS = {
    "NOT_CONFIGURED": "Not Configured", "DATASET_READY": "Dataset Ready",
    "REGISTERED": "Registered",
    "TRAINING": "Training", "TRAINED": "Trained", "EVALUATED": "Evaluated",
    "APPROVED": "Approved", "DEPLOYED": "Deployed", "RETIRED": "Retired",
    "ARCHIVED": "Archived",
    "FAILED": "Failed", "NOT_TRAINED": "Model Not Trained",
}
TRANSITIONS = {
    "NOT_CONFIGURED": {"DATASET_READY", "REGISTERED", "ARCHIVED"},
    "DATASET_READY": {"TRAINING", "TRAINED", "ARCHIVED", "FAILED"},
    "REGISTERED": {"DATASET_READY", "TRAINING", "TRAINED", "ARCHIVED", "FAILED"},
    "TRAINING": {"TRAINED", "FAILED", "ARCHIVED"},
    "TRAINED": {"EVALUATED", "ARCHIVED", "FAILED"},
    "EVALUATED": {"APPROVED", "ARCHIVED", "FAILED"},
    "APPROVED": {"DEPLOYED", "RETIRED", "ARCHIVED"},
    "DEPLOYED": {"RETIRED", "ARCHIVED", "APPROVED"},
    "RETIRED": set(),
    "ARCHIVED": set(),
    "FAILED": {"REGISTERED", "ARCHIVED"},
}


class LifecycleError(ValueError):
    pass


def is_synthetic(db: Session, version: ModelVersion) -> bool:
    for blob in (version.metrics_json, version.config_json):
        if blob:
            try:
                if json.loads(blob).get("is_synthetic"):
                    return True
            except (ValueError, AttributeError):
                pass
    if version.dataset_id:
        dataset = db.get(AiDataset, version.dataset_id)
        if dataset and dataset.source_type == "SYNTHETIC_SMOKE":
            return True
    artifact = load_artifact(version)
    if artifact and artifact.get("is_synthetic"):
        return True
    return False


def load_artifact(version: ModelVersion) -> dict | None:
    """Load + verify: checksum must match the registry record and the
    artifact must carry finite coefficients for the documented features.
    A tampered/replaced storage file therefore never serves predictions."""
    if not version.artifact_uri:
        return None
    try:
        raw = get_storage().read("ai-models", version.artifact_uri)
        if version.artifact_checksum and (
                hashlib.sha256(raw).hexdigest() != version.artifact_checksum):
            return None
        artifact = json.loads(raw.decode("utf-8"))
        from app.modules.ai.training.linear import FEATURES
        if artifact.get("feature_names") != FEATURES:
            return None
        numeric = [artifact["intercept"], *artifact["coefficients"].values(),
                   *artifact["means"].values(), *artifact["stds"].values()]
        if not all(isinstance(v, (int, float)) and math.isfinite(v)
                   for v in numeric):
            return None
        if any(v <= 0 for v in artifact["stds"].values()):
            return None
        return artifact
    except Exception:
        return None


def inference_check(version: ModelVersion) -> bool:
    artifact = load_artifact(version)
    if not artifact:
        return False
    try:
        dummy = {name: artifact["means"][name] for name in artifact["feature_names"]}
        value = predict_row(artifact, dummy)
        return value == value and abs(value) != float("inf")  # finite
    except Exception:
        return False


def transition(db: Session, version: ModelVersion, new_status: str) -> ModelVersion:
    new_status = (new_status or "").upper()
    if new_status not in STATUSES:
        raise LifecycleError(f"unknown status '{new_status}'")
    if new_status == version.status:
        return version
    if new_status not in TRANSITIONS.get(version.status, set()):
        raise LifecycleError(
            f"cannot move {version.status} -> {new_status}; allowed: "
            f"{sorted(TRANSITIONS.get(version.status, set())) or 'none'}")
    if new_status in ("APPROVED", "DEPLOYED") and is_synthetic(db, version):
        raise LifecycleError(
            "synthetic-smoke models can never be approved or deployed")
    if new_status in ("TRAINED", "EVALUATED") and not (
            version.artifact_uri and version.metrics_json):
        # Status labels must reflect reality: a manually created version
        # cannot be marked Trained/Evaluated without a real trained
        # artifact + evaluation metrics behind it.
        raise LifecycleError(
            f"{new_status} requires a trained artifact and evaluation metrics; "
            "train the model instead of setting the status manually")
    if new_status == "APPROVED":
        try:
            metrics = json.loads(version.metrics_json or "{}")
        except ValueError:
            metrics = {}
        if not isinstance(metrics, dict) or not all(
                isinstance(metrics.get(k), (int, float))
                and math.isfinite(metrics[k]) for k in ("mae", "rmse")):
            raise LifecycleError(
                "approval requires real evaluation metrics (mae/rmse)")
    if new_status == "DEPLOYED":
        if not version.artifact_uri or not version.artifact_checksum:
            raise LifecycleError("deployment requires a stored artifact + checksum")
        if not inference_check(version):
            raise LifecycleError("deployment inference check failed (artifact unreadable)")
        # Demote any other deployed version of the same model.
        others = db.scalars(select(ModelVersion).where(
            ModelVersion.model_id == version.model_id,
            ModelVersion.status == "DEPLOYED",
            ModelVersion.id != version.id)).all()
        for other in others:
            other.status = "APPROVED"
    version.status = new_status
    db.flush()
    return version


def deployed_version(db: Session, model_name: str) -> ModelVersion | None:
    metadata = db.scalar(select(ModelMetadata).where(ModelMetadata.name == model_name))
    if not metadata:
        return None
    return db.scalar(select(ModelVersion).where(
        ModelVersion.model_id == metadata.id,
        ModelVersion.status == "DEPLOYED").order_by(ModelVersion.created_at.desc()))


def version_out(db: Session, v: ModelVersion) -> dict:
    return {
        "id": v.id, "model_id": v.model_id, "version": v.version,
        "status": v.status,
        "status_label": STATUS_LABELS.get(v.status, v.status),
        "metrics": json.loads(v.metrics_json) if v.metrics_json else None,
        "artifact_uri": v.artifact_uri, "artifact_checksum": v.artifact_checksum,
        "dataset_id": v.dataset_id, "is_synthetic": is_synthetic(db, v),
        "trained_at": v.trained_at.isoformat() if v.trained_at else None,
        "previous_version_id": v.previous_version_id,
        "config": json.loads(v.config_json) if v.config_json else None,
        "created_at": v.created_at.isoformat() if v.created_at else None,
    }
