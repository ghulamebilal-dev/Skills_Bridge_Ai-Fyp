"""Phase 3 AI API (prefix /api/v1/ai).

Access decisions (documented): assistant = STUDENT + TEACHER (teachers get
own-profile/marketplace/document tools only; student-data tools are
role-blocked in the tool registry); psychologist/admin are denied the
assistant. Recommendations/adaptive/prediction = STUDENT. Teacher
draft/insights = TEACHER (own aggregates, never wellbeing data).
Admin registry/datasets/training/evaluation = ADMIN. Documents: any
authenticated user, PRIVATE by default, SHARED = any authenticated,
PUBLIC_SAMPLE = admin only; reads are own+shared+sample (404 otherwise).
"""
import hashlib
import json

from fastapi import (APIRouter, Depends, File, Form, HTTPException, Query,
                     Request, UploadFile)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import get_current_user, require_roles
from app.core.phase2 import rate_limit
from app.core.storage import get_storage
from app.db.models import Role, User
from app.db.models_phase2 import (AiConversation, ModelMetadata, ModelVersion,
                                  StudentFeatureRecord)
from app.db.models_phase3 import (AdaptiveSession, AiDataset, AiDocument,
                                  AiEvaluation, AiExecution, AiFeedback,
                                  AiMessage)
from app.db.session import get_db
from app.modules.ai.embeddings.providers import get_embedding_provider
from app.modules.ai.evaluation.metrics import (precision_at_k, recall_at_k,
                                               retrieval_report)
from app.modules.ai.orchestration.graph import run_assistant
from app.modules.ai.performance_prediction.features import compute_features
from app.modules.ai.providers.llm import get_llm_provider
from app.modules.ai.rag.pipeline import (ALLOWED_TYPES, document_out,
                                         ingest_document, search_documents,
                                         visible_documents_query)
from app.modules.ai.recommendations.engine import (recommend_courses,
                                                   recommend_teachers)
from app.modules.ai.registry.lifecycle import (STATUS_LABELS, LifecycleError,
                                               is_synthetic, transition,
                                               version_out)
from app.modules.ai.schemas import (AdaptiveAnswerIn, AdaptiveSessionIn, ChatIn,
                                    DocumentSearchIn, FeedbackIn, ModelCreateIn,
                                    ModelVersionCreateIn, ModelVersionStatusIn,
                                    RecommendationEvalIn, RetrievalEvalIn,
                                    TeacherDraftIn, TrainIn)
from app.modules.ai.services import (adaptive_out, answer_adaptive,
                                     create_adaptive_session, prediction_for,
                                     teacher_draft, teacher_insights,
                                     train_model)
from app.modules.ai.training.linear import parse_and_validate_csv
from app.modules.ai.wellbeing.status import wellbeing_ai_status

router = APIRouter(prefix="/ai", tags=["ai"])


def _safe_json_list(raw) -> list:
    try:
        value = json.loads(raw) if raw else []
        return value if isinstance(value, list) else []
    except ValueError:
        return []
student_only = require_roles(Role.STUDENT)
teacher_only = require_roles(Role.TEACHER)
admin_only = require_roles(Role.ADMIN)
assistant_users = require_roles(Role.STUDENT, Role.TEACHER)


def ai_rate_limit(bucket: str):
    async def _check(request: Request) -> None:
        await rate_limit(bucket, limit=get_settings().ai_rate_limit_per_minute)(request)
    return _check


def _models_payload(db: Session) -> list[dict]:
    out = []
    for m in db.scalars(select(ModelMetadata).order_by(ModelMetadata.name)).all():
        versions = db.scalars(select(ModelVersion).where(
            ModelVersion.model_id == m.id)
            .order_by(ModelVersion.created_at.desc())).all()
        latest = versions[0] if versions else None
        status = latest.status if latest else "NOT_CONFIGURED"
        out.append({"id": m.id, "name": m.name, "task": m.task,
                    "description": m.description, "status": status,
                    "status_label": STATUS_LABELS.get(status, status),
                    "versions": [version_out(db, v) for v in versions]})
    return out


@router.get("/status")
def ai_status(db: Session = Depends(get_db),
              user: User = Depends(get_current_user)):
    provider = get_llm_provider()
    embedding = get_embedding_provider()
    models = _models_payload(db)
    return {
        "phase": 3,
        "ai_configured": provider.configured,
        "provider": provider.status(),
        "embedding": embedding.status(),
        "models": [{"name": m["name"], "task": m["task"], "status": m["status"],
                    "status_label": m["status_label"]} for m in models],
        "registered_models": [{"name": m["name"], "task": m["task"]} for m in models],
        "detail": ("Assistant with allowlisted read/draft tools, hybrid RAG "
                   "over your documents, baseline hybrid recommendations, "
                   "uncalibrated IRT adaptive practice and an ML registry. "
                   + ("An LLM provider is configured." if provider.configured else
                      "No LLM provider is configured, so the assistant runs in "
                      "labelled deterministic fallback mode. No trained model "
                      "is deployed by default.")),
        "irt": {"status": "implemented_uncalibrated", "models": ["1PL", "2PL"],
                "calibrated": False,
                "status_label": "Uncalibrated IRT (difficulty-based item parameters)"},
        "wellbeing": wellbeing_ai_status(),
        "recommendations": {"method": "baseline_hybrid",
                            "status_label": "Baseline Recommendation"},
    }


@router.get("/models")
def list_models(db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    items = [{"name": m["name"], "task": m["task"], "description": m["description"],
              "status": m["status"], "status_label": m["status_label"],
              "versions": [{"version": v["version"], "status": v["status"],
                            "status_label": v["status_label"],
                            "metrics": v["metrics"]} for v in m["versions"]]}
             for m in _models_payload(db)]
    return {"items": items,
            "note": "Seeded rows are NOT_CONFIGURED placeholders; metrics are "
                    "only present for really trained/evaluated versions."}


@router.post("/features/refresh", dependencies=[Depends(ai_rate_limit("ai-features"))])
def refresh_features(db: Session = Depends(get_db),
                     user: User = Depends(student_only)):
    features = compute_features(db, user)
    features = {"academic_level": user.student_profile.academic_level
                if user.student_profile else None, **features}
    record = StudentFeatureRecord(student_id=user.id,
                                  features_json=json.dumps(features),
                                  source="baseline_rules")
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"id": record.id, "features": features, "source": record.source,
            "note": "Feature snapshot from your real activity."}


@router.get("/wellbeing/status")
def wellbeing_status(user: User = Depends(require_roles(
        Role.STUDENT, Role.PSYCHOLOGIST, Role.ADMIN))):
    # Teachers are deliberately denied (403) — no wellbeing AI surface.
    return wellbeing_ai_status()


# --------------------------------------------------------------- assistant --
@router.post("/assistant/chat", dependencies=[Depends(ai_rate_limit("ai-chat"))])
def assistant_chat(payload: ChatIn, db: Session = Depends(get_db),
                   user: User = Depends(assistant_users)):
    conversation = None
    if payload.conversation_id:
        conversation = db.scalar(select(AiConversation).where(
            AiConversation.id == payload.conversation_id,
            AiConversation.user_id == user.id))
        if conversation is None:
            raise HTTPException(404, "Conversation not found")
    result = run_assistant(db, user, payload.message, conversation,
                           payload.language)
    db.commit()
    return result


@router.get("/assistant/conversations")
def list_conversations(db: Session = Depends(get_db),
                       user: User = Depends(assistant_users)):
    conversations = db.scalars(select(AiConversation).where(
        AiConversation.user_id == user.id)
        .order_by(AiConversation.updated_at.desc()).limit(50)).all()
    items = []
    for c in conversations:
        count = int(db.scalar(select(func.count()).select_from(AiMessage).where(
            AiMessage.conversation_id == c.id)) or 0)
        items.append({"id": c.id, "title": c.title,
                      "created_at": c.created_at.isoformat() if c.created_at else None,
                      "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                      "message_count": count})
    return {"items": items}


def _own_conversation(db: Session, user: User, conversation_id: str) -> AiConversation:
    conversation = db.scalar(select(AiConversation).where(
        AiConversation.id == conversation_id, AiConversation.user_id == user.id))
    if conversation is None:
        raise HTTPException(404, "Conversation not found")
    return conversation


@router.get("/assistant/conversations/{conversation_id}")
def conversation_detail(conversation_id: str, db: Session = Depends(get_db),
                        user: User = Depends(assistant_users)):
    conversation = _own_conversation(db, user, conversation_id)
    messages = db.scalars(select(AiMessage).where(
        AiMessage.conversation_id == conversation.id)
        .order_by(AiMessage.created_at.desc(), AiMessage.id.desc())
        .limit(200)).all()[::-1]
    feedback_by_message = {
        f.message_id: f for f in db.scalars(select(AiFeedback).where(
            AiFeedback.message_id.in_([m.id for m in messages] or [""]),
            AiFeedback.user_id == user.id)).all()}
    out = []
    for m in messages:
        feedback = feedback_by_message.get(m.id)
        out.append({
            "id": m.id, "role": m.role, "content": m.content,
            "language": m.language, "intent": m.intent, "mode": m.mode,
            "citations": _safe_json_list(m.citations_json),
            "tools_used": _safe_json_list(m.tools_json),
            "created_at": m.created_at.isoformat() if m.created_at else None,
            "feedback": ({"rating": feedback.rating, "comment": feedback.comment}
                         if feedback else None)})
    return {"id": conversation.id, "title": conversation.title, "messages": out}


@router.post("/assistant/messages/{message_id}/feedback")
def message_feedback(message_id: str, payload: FeedbackIn,
                     db: Session = Depends(get_db),
                     user: User = Depends(assistant_users)):
    message = db.get(AiMessage, message_id)
    if message is None:
        raise HTTPException(404, "Message not found")
    _own_conversation(db, user, message.conversation_id)
    if message.role != "assistant":
        raise HTTPException(400, "Feedback applies to assistant messages")
    feedback = db.scalar(select(AiFeedback).where(
        AiFeedback.message_id == message.id, AiFeedback.user_id == user.id))
    if feedback is None:
        feedback = AiFeedback(message_id=message.id, user_id=user.id,
                              rating=payload.rating, comment=payload.comment)
        db.add(feedback)
    else:
        feedback.rating, feedback.comment = payload.rating, payload.comment
    db.commit()
    return {"message_id": message.id, "rating": feedback.rating,
            "comment": feedback.comment}


# --------------------------------------------------------------- documents --
async def _read_upload(file: UploadFile, max_mb: int) -> bytes:
    chunks, total = [], 0
    while chunk := await file.read(1024 * 1024):
        total += len(chunk)
        if total > max_mb * 1024 * 1024:
            raise HTTPException(413, f"File exceeds {max_mb} MB limit")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(400, "Empty file")
    return data


@router.post("/documents", status_code=201,
             dependencies=[Depends(ai_rate_limit("ai-documents"))])
async def upload_document(file: UploadFile = File(...),
                          title: str | None = Form(default=None),
                          visibility: str = Form(default="PRIVATE"),
                          db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    visibility = (visibility or "PRIVATE").upper()
    if visibility not in ("PRIVATE", "SHARED", "PUBLIC_SAMPLE"):
        raise HTTPException(400, "visibility must be PRIVATE, SHARED or PUBLIC_SAMPLE")
    if visibility == "PUBLIC_SAMPLE" and user.role != Role.ADMIN:
        raise HTTPException(403, "Only admins can publish PUBLIC_SAMPLE documents")
    owned = int(db.scalar(select(func.count()).select_from(AiDocument).where(
        AiDocument.owner_id == user.id)) or 0)
    if owned >= 100:
        raise HTTPException(409, "Document quota reached (100 documents); "
                                 "delete a document before uploading more")
    filename = file.filename or "document"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    content_type = file.content_type or ""
    # Extension AND content type must agree (an .exe labelled text/plain is
    # rejected); octet-stream is accepted only with an allowed extension,
    # and content is still magic/binary checked during extraction.
    allowed_for_ext = {
        ".pdf": {"application/pdf", "application/octet-stream"},
        ".txt": {"text/plain", "application/octet-stream"},
        ".md": {"text/markdown", "text/x-markdown", "text/plain",
                "application/octet-stream"},
        ".markdown": {"text/markdown", "text/x-markdown", "text/plain",
                      "application/octet-stream"},
    }
    if ext not in allowed_for_ext or (
            content_type and content_type not in allowed_for_ext[ext]):
        raise HTTPException(415, "Upload a PDF, TXT or MD document")
    if content_type not in ALLOWED_TYPES:
        content_type = {".pdf": "application/pdf", ".md": "text/markdown",
                        ".markdown": "text/markdown"}.get(ext, "text/plain")
    data = await _read_upload(file, get_settings().ai_max_document_mb)
    document = AiDocument(
        owner_id=user.id, title=(title or filename)[:300], filename=filename[:300],
        content_type=content_type, visibility=visibility,
        is_sample=visibility == "PUBLIC_SAMPLE", status="PENDING")
    document.storage_key = get_storage().save("ai-documents", data, ext or ".txt")
    db.add(document)
    db.flush()
    ingest_document(db, document, data)
    audit(db, user, "ai.document.upload", "ai_document", document.id,
          f"visibility={visibility} status={document.status}")
    db.commit()
    db.refresh(document)
    return document_out(db, document, user)


@router.get("/documents")
def list_documents(db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    docs = db.scalars(visible_documents_query(user)
                      .order_by(AiDocument.created_at.desc()).limit(100)).all()
    return {"items": [document_out(db, d, user) for d in docs]}


@router.get("/documents/{document_id}")
def document_detail(document_id: str, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    doc = db.scalar(visible_documents_query(user).where(AiDocument.id == document_id))
    if doc is None:
        raise HTTPException(404, "Document not found")
    return document_out(db, doc, user)


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    doc = db.get(AiDocument, document_id)
    if doc is None or (doc.owner_id != user.id and user.role != Role.ADMIN):
        raise HTTPException(404, "Document not found")
    if doc.storage_key:
        get_storage().delete("ai-documents", doc.storage_key)
    audit(db, user, "ai.document.delete", "ai_document", doc.id)
    db.delete(doc)
    db.commit()
    return {"deleted": True, "id": document_id}


@router.post("/documents/search",
             dependencies=[Depends(ai_rate_limit("ai-doc-search"))])
def documents_search(payload: DocumentSearchIn, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    return search_documents(db, user, payload.query, payload.top_k)


# ----------------------------------------------------------- recommendations --
@router.get("/recommendations/teachers", dependencies=[Depends(ai_rate_limit("ai-recs"))])
def teacher_recommendations(limit: int = Query(default=6, ge=1, le=20),
                            subject: str | None = None,
                            max_budget: int | None = Query(default=None, ge=0),
                            level: str | None = None,
                            db: Session = Depends(get_db),
                            user: User = Depends(student_only)):
    items = recommend_teachers(db, user, limit=limit, subject=subject,
                               max_budget=max_budget, level=level)
    db.commit()
    return {"method": "baseline_hybrid", "status_label": "Baseline Recommendation",
            "items": items}


@router.get("/recommendations/courses", dependencies=[Depends(ai_rate_limit("ai-recs"))])
def course_recommendations(limit: int = Query(default=6, ge=1, le=20),
                           db: Session = Depends(get_db),
                           user: User = Depends(student_only)):
    items = recommend_courses(db, user, limit=limit)
    db.commit()
    return {"method": "baseline_hybrid", "status_label": "Baseline Recommendation",
            "items": items}


# ---------------------------------------------------------------- adaptive --
@router.post("/adaptive/sessions", status_code=201, dependencies=[Depends(ai_rate_limit("ai-adaptive"))])
def create_adaptive(payload: AdaptiveSessionIn, db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    session = create_adaptive_session(db, user, payload)
    db.commit()
    db.refresh(session)
    return adaptive_out(db, session)


def _own_session(db: Session, user: User, session_id: str) -> AdaptiveSession:
    session = db.scalar(select(AdaptiveSession).where(
        AdaptiveSession.id == session_id, AdaptiveSession.student_id == user.id))
    if session is None:
        raise HTTPException(404, "Adaptive session not found")
    return session


@router.get("/adaptive/sessions/{session_id}")
def adaptive_detail(session_id: str, db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    return adaptive_out(db, _own_session(db, user, session_id))


@router.post("/adaptive/sessions/{session_id}/answer", dependencies=[Depends(ai_rate_limit("ai-adaptive"))])
def adaptive_answer(session_id: str, payload: AdaptiveAnswerIn,
                    db: Session = Depends(get_db),
                    user: User = Depends(student_only)):
    session = _own_session(db, user, session_id)
    last_correct = answer_adaptive(db, session, payload.question_id,
                                   payload.selected_option)
    db.commit()
    db.refresh(session)
    return adaptive_out(db, session, last_correct=last_correct)


# -------------------------------------------------------------- prediction --
@router.get("/performance/prediction", dependencies=[Depends(ai_rate_limit("ai-prediction"))])
def performance_prediction(db: Session = Depends(get_db),
                           user: User = Depends(student_only)):
    return prediction_for(db, user)


# ----------------------------------------------------------------- teacher --
@router.post("/teacher/draft", dependencies=[Depends(ai_rate_limit("ai-draft"))])
def draft(payload: TeacherDraftIn, user: User = Depends(teacher_only)):
    return teacher_draft(payload)


@router.get("/teacher/insights", dependencies=[Depends(ai_rate_limit("ai-insights"))])
def insights(db: Session = Depends(get_db), user: User = Depends(teacher_only)):
    return teacher_insights(db, user)


# ------------------------------------------------------------------- admin --
def _dataset_out(d: AiDataset) -> dict:
    schema = json.loads(d.schema_json) if d.schema_json else None
    return {"id": d.id, "name": d.name, "version": d.version, "task": d.task,
            "source_type": d.source_type, "status": d.status,
            "row_count": d.row_count, "checksum": d.checksum,
            "is_synthetic": d.source_type == "SYNTHETIC_SMOKE",
            "validation": (schema or {}).get("validation"),
            "schema": schema,
            "created_at": d.created_at.isoformat() if d.created_at else None}


@router.get("/admin/overview")
def admin_overview(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    total = int(db.scalar(select(func.count()).select_from(AiExecution)) or 0)
    errors = int(db.scalar(select(func.count()).select_from(AiExecution).where(
        AiExecution.status == "ERROR")) or 0)
    avg = db.scalar(select(func.avg(AiExecution.duration_ms)))
    positive = int(db.scalar(select(func.count()).select_from(AiFeedback).where(
        AiFeedback.rating == 1)) or 0)
    negative = int(db.scalar(select(func.count()).select_from(AiFeedback).where(
        AiFeedback.rating == -1)) or 0)
    return {
        "provider": get_llm_provider().status(),
        "embedding": get_embedding_provider().status(),
        "executions": {"total": total, "errors": errors,
                       "avg_duration_ms": round(float(avg), 1) if avg else None},
        "models": _models_payload(db),
        "datasets": [_dataset_out(d) for d in db.scalars(
            select(AiDataset).order_by(AiDataset.created_at.desc()).limit(50)).all()],
        "feedback": {"positive": positive, "negative": negative},
        "wellbeing": wellbeing_ai_status(),
    }


@router.get("/admin/executions")
def admin_executions(limit: int = Query(default=50, ge=1, le=200),
                     db: Session = Depends(get_db),
                     admin: User = Depends(admin_only)):
    rows = db.scalars(select(AiExecution)
                      .order_by(AiExecution.created_at.desc()).limit(limit)).all()
    return {"items": [{
        "id": e.id, "request_id": e.request_id, "user_id": e.user_id,
        "workflow": e.workflow, "intent": e.intent, "provider": e.provider,
        "model": e.model, "mode": e.mode, "status": e.status,
        "duration_ms": e.duration_ms, "prompt_tokens": e.prompt_tokens,
        "completion_tokens": e.completion_tokens,
        "tools_used": json.loads(e.tools_json) if e.tools_json else [],
        "error": e.error,
        "created_at": e.created_at.isoformat() if e.created_at else None}
        for e in rows]}


@router.get("/admin/models")
def admin_models(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    return {"items": _models_payload(db)}


@router.post("/admin/models", status_code=201)
def admin_create_model(payload: ModelCreateIn, db: Session = Depends(get_db),
                       admin: User = Depends(admin_only)):
    if db.scalar(select(ModelMetadata).where(ModelMetadata.name == payload.name)):
        raise HTTPException(409, "A model with this name already exists")
    metadata = ModelMetadata(name=payload.name, task=payload.task,
                             description=payload.description)
    db.add(metadata)
    db.flush()
    db.add(ModelVersion(model_id=metadata.id, version="0.0.0-not-configured",
                        status="NOT_CONFIGURED"))
    audit(db, admin, "ai.model.create", "model_metadata", metadata.id, payload.name)
    db.commit()
    return [m for m in _models_payload(db) if m["id"] == metadata.id][0]


@router.post("/admin/models/{model_id}/versions", status_code=201)
def admin_create_version(model_id: str, payload: ModelVersionCreateIn,
                         db: Session = Depends(get_db),
                         admin: User = Depends(admin_only)):
    metadata = db.get(ModelMetadata, model_id)
    if metadata is None:
        raise HTTPException(404, "Model not found")
    if db.scalar(select(ModelVersion).where(
            ModelVersion.model_id == model_id,
            ModelVersion.version == payload.version)):
        raise HTTPException(409, "Version already exists for this model")
    version = ModelVersion(model_id=model_id, version=payload.version,
                           status="REGISTERED")
    db.add(version)
    db.flush()
    audit(db, admin, "ai.model_version.create", "model_version", version.id,
          payload.version)
    db.commit()
    db.refresh(version)
    return version_out(db, version)


@router.patch("/admin/model-versions/{version_id}/status")
def admin_version_status(version_id: str, payload: ModelVersionStatusIn,
                         db: Session = Depends(get_db),
                         admin: User = Depends(admin_only)):
    version = db.get(ModelVersion, version_id)
    if version is None:
        raise HTTPException(404, "Model version not found")
    try:
        transition(db, version, payload.status)
    except LifecycleError as exc:
        db.rollback()
        raise HTTPException(409, str(exc))
    audit(db, admin, "ai.model_version.status", "model_version", version.id,
          version.status)
    db.commit()
    db.refresh(version)
    return version_out(db, version)


@router.get("/admin/datasets")
def admin_datasets(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    return {"items": [_dataset_out(d) for d in db.scalars(
        select(AiDataset).order_by(AiDataset.created_at.desc()).limit(100)).all()]}


@router.post("/admin/datasets", status_code=201)
async def admin_create_dataset(file: UploadFile = File(...),
                               name: str = Form(...),
                               task: str = Form(default="performance_prediction"),
                               source_type: str = Form(default="REAL"),
                               version: str = Form(default="1"),
                               db: Session = Depends(get_db),
                               admin: User = Depends(admin_only)):
    source_type = (source_type or "REAL").upper()
    if source_type not in ("REAL", "SYNTHETIC_SMOKE"):
        raise HTTPException(400, "source_type must be REAL or SYNTHETIC_SMOKE")
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(415, "Upload a CSV dataset")
    data = await _read_upload(file, get_settings().ai_max_document_mb)
    rows, report = parse_and_validate_csv(data)
    dataset = AiDataset(
        name=name[:200], version=version[:60], task=task[:120],
        source_type=source_type,
        status="DATASET_READY" if report["valid"] else "INVALID",
        schema_json=json.dumps({"validation": report}),
        row_count=len(rows), checksum=hashlib.sha256(data).hexdigest(),
        created_by=admin.id)
    dataset.storage_key = get_storage().save("ai-datasets", data, ".csv")
    db.add(dataset)
    db.flush()
    audit(db, admin, "ai.dataset.create", "ai_dataset", dataset.id,
          f"{source_type} rows={len(rows)} valid={report['valid']}")
    db.commit()
    db.refresh(dataset)
    return _dataset_out(dataset)


@router.post("/admin/train", dependencies=[Depends(ai_rate_limit("ai-train"))])
def admin_train(payload: TrainIn, db: Session = Depends(get_db),
                admin: User = Depends(admin_only)):
    dataset = db.get(AiDataset, payload.dataset_id)
    if dataset is None:
        raise HTTPException(404, "Dataset not found")
    version = train_model(db, admin, dataset, payload.algorithm, payload.alpha)
    audit(db, admin, "ai.train", "model_version", version.id,
          f"dataset={dataset.id} synthetic={is_synthetic(db, version)}")
    db.commit()
    db.refresh(version)
    return version_out(db, version)


@router.get("/admin/evaluations")
def admin_evaluations(db: Session = Depends(get_db),
                      admin: User = Depends(admin_only)):
    rows = db.scalars(select(AiEvaluation)
                      .order_by(AiEvaluation.created_at.desc()).limit(100)).all()
    return {"items": [{
        "id": e.id, "kind": e.kind, "model_version_id": e.model_version_id,
        "dataset_id": e.dataset_id, "is_synthetic": e.is_synthetic,
        "metrics": json.loads(e.metrics_json) if e.metrics_json else None,
        "created_at": e.created_at.isoformat() if e.created_at else None}
        for e in rows]}


@router.post("/admin/evaluate/retrieval")
def admin_evaluate_retrieval(payload: RetrievalEvalIn,
                             db: Session = Depends(get_db),
                             admin: User = Depends(admin_only)):
    per_query, details = [], []
    for item in payload.queries:
        query = str(item.get("query", ""))[:500]
        relevant = [str(x) for x in item.get("relevant_document_ids", [])]
        # Fetch extra chunks before deduping to documents so recall@k/MRR
        # are computed over up to k distinct documents, not k chunks.
        results = search_documents(db, admin, query,
                                   top_k=min(20, payload.k * 4))["results"]
        ranked, seen = [], set()
        for r in results:
            if r["document_id"] not in seen:
                seen.add(r["document_id"])
                ranked.append(r["document_id"])
        per_query.append({"ranked_ids": ranked, "relevant_ids": relevant})
        details.append({"query": query, "ranked_document_ids": ranked,
                        "relevant_document_ids": relevant})
    report = retrieval_report(per_query, payload.k)
    db.add(AiEvaluation(kind="retrieval", metrics_json=json.dumps(report),
                        report_json=json.dumps({"details": details}),
                        is_synthetic=False))
    audit(db, admin, "ai.evaluate.retrieval", "ai_evaluation", None,
          f"queries={len(per_query)}")
    db.commit()
    return {**report, "details": details,
            "note": "Computed against documents visible to the admin "
                    "(own + shared + public sample)."}


@router.post("/admin/evaluate/recommendations")
def admin_evaluate_recommendations(payload: RecommendationEvalIn,
                                   db: Session = Depends(get_db),
                                   admin: User = Depends(admin_only)):
    """Simplified judgement format: one ranked list vs relevant ids.
    precision@k / recall@k are computed exactly from the supplied ids."""
    metrics = {"k": payload.k,
               "precision_at_k": round(precision_at_k(
                   payload.ranked_ids, payload.relevant_ids, payload.k), 4),
               "recall_at_k": round(recall_at_k(
                   payload.ranked_ids, payload.relevant_ids, payload.k), 4)}
    db.add(AiEvaluation(kind="recommendation", metrics_json=json.dumps(metrics),
                        report_json=json.dumps({
                            "ranked_ids": payload.ranked_ids,
                            "relevant_ids": payload.relevant_ids}),
                        is_synthetic=False))
    audit(db, admin, "ai.evaluate.recommendations", "ai_evaluation", None)
    db.commit()
    return metrics
