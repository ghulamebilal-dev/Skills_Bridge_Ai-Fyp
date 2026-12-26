"""Phase 3 service layer: adaptive sessions, training runs, prediction,
teacher drafting/insights. Router stays thin; rules live here + subpackages."""
import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.storage import get_storage
from app.db.models import TeacherService, User
from app.db.models_phase2 import (Assessment, AssessmentAttempt,
                                  AssessmentQuestion, AttemptStatus, CourseModule,
                                  Enrollment, EnrollmentStatus, Lesson,
                                  LessonProgress, ModelMetadata, ModelVersion)
from app.db.models_phase3 import (AdaptiveResponse, AdaptiveSession,
                                  AiDataset, AiEvaluation)
from app.modules.ai.adaptive_learning.irt import (estimate_theta_eap, item_params,
                                                  select_next_question)
from app.modules.ai.orchestration.graph import detect_language
from app.modules.ai.performance_prediction.features import compute_features
from app.modules.ai.providers.llm import LLMNotConfigured, LLMProviderError, get_llm_provider
from app.modules.ai.registry.lifecycle import deployed_version, load_artifact
from app.modules.ai.training.linear import (FEATURES, TARGET, artifact_bytes,
                                            checksum, fit_linear,
                                            parse_and_validate_csv, predict_row,
                                            regression_metrics, split_rows)

# ------------------------------------------------------------- adaptive -----
def _question_pool(db: Session, session: AdaptiveSession):
    # Practice bank only — graded assessments are excluded so adaptive
    # correctness feedback can never leak a graded answer key.
    query = select(AssessmentQuestion).join(
        Assessment, AssessmentQuestion.assessment_id == Assessment.id).where(
        Assessment.is_published.is_(True),
        Assessment.is_practice.is_(True))
    if session.assessment_id:
        query = query.where(Assessment.id == session.assessment_id)
    if session.subject:
        query = query.where(Assessment.subject_name.ilike(session.subject))
    if session.topic:
        escaped = (session.topic.replace("\\", "\\\\")
                   .replace("%", "\\%").replace("_", "\\_"))
        query = query.where(AssessmentQuestion.topic.ilike(
            f"%{escaped}%", escape="\\"))
    return list(db.scalars(query.order_by(AssessmentQuestion.id)).all())


def _question_out(q: AssessmentQuestion) -> dict:
    # Never includes correct_option_index.
    return {"id": q.id, "text": q.prompt, "options": json.loads(q.options_json),
            "topic": q.topic, "difficulty": q.difficulty.value}


def adaptive_out(db: Session, session: AdaptiveSession,
                 last_correct: bool | None = None) -> dict:
    responses = db.scalars(select(AdaptiveResponse).where(
        AdaptiveResponse.session_id == session.id)).all()
    current = (db.get(AssessmentQuestion, session.current_question_id)
               if session.current_question_id and session.status == "ACTIVE" else None)
    out = {
        "id": session.id, "status": session.status,
        "theta": session.theta, "theta_se": session.theta_se,
        "calibrated": session.calibrated,
        "status_label": ("Calibrated IRT" if session.calibrated else
                         "Uncalibrated IRT (difficulty-based item parameters)"),
        "subject": session.subject, "topic": session.topic,
        "assessment_id": session.assessment_id,
        "question": _question_out(current) if current else None,
        "answered": len(responses), "total_planned": session.max_questions,
    }
    if last_correct is not None:
        out["last_correct"] = last_correct
    if session.status == "COMPLETED":
        by_topic: dict[str, list[bool]] = {}
        for r in responses:
            by_topic.setdefault(r.topic or "General", []).append(r.is_correct)
        topic_performance = [
            {"topic": t, "answered": len(v), "correct": sum(v),
             "accuracy_percent": round(100 * sum(v) / len(v), 1)}
            for t, v in sorted(by_topic.items())]
        out["summary"] = {
            "theta": session.theta, "theta_se": session.theta_se,
            "calibrated": session.calibrated,
            "correct": sum(1 for r in responses if r.is_correct),
            "answered": len(responses),
            "topic_performance": topic_performance,
            "gaps": [t["topic"] for t in topic_performance
                     if t["accuracy_percent"] < 60],
        }
    return out


def create_adaptive_session(db: Session, student: User, payload) -> AdaptiveSession:
    if payload.assessment_id:
        assessment = db.get(Assessment, payload.assessment_id)
        if assessment is None or not assessment.is_published:
            raise HTTPException(404, "Published assessment not found")
        if not assessment.is_practice:
            raise HTTPException(
                409, "Adaptive practice uses the practice item bank only; "
                     "graded assessments are not available for adaptive "
                     "sessions (answer-key protection)")
    session = AdaptiveSession(
        student_id=student.id, assessment_id=payload.assessment_id,
        subject=payload.subject or (assessment.subject_name if payload.assessment_id else None),
        topic=payload.topic, status="ACTIVE", theta=0.0, theta_se=1.0)
    db.add(session)
    db.flush()
    pool = _question_pool(db, session)
    if not pool:
        db.rollback()
        raise HTTPException(404, "No published practice questions match this "
                                 "subject/topic yet")
    session.max_questions = max(1, min(payload.max_questions or 10, 20, len(pool)))
    session.calibrated = all(item_params(q)[2] for q in pool)
    nxt = select_next_question(session.theta, pool)
    session.current_question_id = nxt.id if nxt else None
    db.flush()
    return session


def answer_adaptive(db: Session, session: AdaptiveSession, question_id: str,
                    selected_option: int) -> bool:
    if session.status != "ACTIVE":
        raise HTTPException(409, "This adaptive session is already completed")
    if question_id != session.current_question_id:
        raise HTTPException(400, "Answer the current question (question order is adaptive)")
    question = db.get(AssessmentQuestion, question_id)
    if question is None:
        raise HTTPException(404, "Question not found")
    options = json.loads(question.options_json)
    if selected_option >= len(options):
        raise HTTPException(400, "selected_option is outside the options list")
    is_correct = selected_option == question.correct_option_index
    b, a, _ = item_params(question)
    response = AdaptiveResponse(session_id=session.id, question_id=question.id,
                                selected_option=selected_option,
                                is_correct=is_correct, difficulty_b=b,
                                discrimination_a=a, topic=question.topic)
    db.add(response)
    try:
        db.flush()
    except Exception:
        db.rollback()
        raise HTTPException(409, "This question was already answered")
    responses = db.scalars(select(AdaptiveResponse).where(
        AdaptiveResponse.session_id == session.id)
        .order_by(AdaptiveResponse.created_at, AdaptiveResponse.id)).all()
    theta, se = estimate_theta_eap(
        [(r.is_correct, r.difficulty_b, r.discrimination_a) for r in responses])
    session.theta, session.theta_se = theta, se
    response.theta_after = theta
    answered_ids = {r.question_id for r in responses}
    if len(responses) >= session.max_questions:
        session.status, session.current_question_id = "COMPLETED", None
    else:
        remaining = [q for q in _question_pool(db, session) if q.id not in answered_ids]
        if not remaining:
            session.status, session.current_question_id = "COMPLETED", None
        else:
            session.current_question_id = select_next_question(theta, remaining).id
    db.flush()
    return is_correct


# -------------------------------------------------------------- training ----
def train_model(db: Session, admin: User, dataset: AiDataset,
                algorithm: str, alpha: float | None) -> ModelVersion:
    if dataset.status not in ("DATASET_READY", "REGISTERED"):
        raise HTTPException(409, f"dataset is {dataset.status}, not DATASET_READY")
    if not dataset.storage_key:
        raise HTTPException(409, "dataset has no stored CSV")
    try:
        raw = get_storage().read("ai-datasets", dataset.storage_key)
    except HTTPException:
        raise HTTPException(409, "dataset file is missing from storage")
    import hashlib as _hashlib
    if dataset.checksum and _hashlib.sha256(raw).hexdigest() != dataset.checksum:
        raise HTTPException(409, "dataset file checksum does not match the "
                                 "registered dataset; refusing to train")
    rows, report = parse_and_validate_csv(raw)
    if not report["valid"]:
        raise HTTPException(422, f"dataset validation failed: {report['errors']}")
    use_alpha = alpha if alpha is not None else (1.0 if algorithm == "ridge" else 0.0)
    if algorithm == "linear":
        use_alpha = 0.0
    train_rows, test_rows = split_rows(rows)
    try:
        artifact = fit_linear(train_rows, alpha=use_alpha)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    metrics = regression_metrics(
        [r[TARGET] for r in test_rows],
        [predict_row(artifact, r) for r in test_rows])
    is_synthetic = dataset.source_type == "SYNTHETIC_SMOKE"
    metrics = {**metrics, "split": "deterministic 80/20 (seed 42)",
               "train_rows": len(train_rows), "is_synthetic": is_synthetic}
    artifact = {**artifact, "is_synthetic": is_synthetic,
                "dataset_id": dataset.id, "dataset_checksum": dataset.checksum}
    data = artifact_bytes(artifact)
    key = get_storage().save("ai-models", data, ".json")

    metadata = db.scalar(select(ModelMetadata).where(
        ModelMetadata.name == "performance_prediction"))
    if metadata is None:
        metadata = ModelMetadata(name="performance_prediction",
                                 task="performance_prediction",
                                 description="Predicts target_percent from learning features.")
        db.add(metadata)
        db.flush()
    previous = db.scalar(select(ModelVersion).where(
        ModelVersion.model_id == metadata.id)
        .order_by(ModelVersion.created_at.desc()))
    count = int(db.scalar(select(func.count()).select_from(ModelVersion).where(
        ModelVersion.model_id == metadata.id)) or 0)
    version = ModelVersion(
        model_id=metadata.id, version=f"v{count + 1}", status="EVALUATED",
        metrics_json=json.dumps(metrics), artifact_uri=key,
        artifact_checksum=checksum(data), dataset_id=dataset.id,
        config_json=json.dumps({"algorithm": algorithm, "alpha": use_alpha,
                                "is_synthetic": is_synthetic}),
        feature_schema_json=json.dumps({"features": FEATURES, "target": TARGET}),
        trained_at=datetime.now(timezone.utc),
        previous_version_id=previous.id if previous else None)
    db.add(version)
    db.flush()
    db.add(AiEvaluation(model_version_id=version.id, dataset_id=dataset.id,
                        kind="regression", metrics_json=json.dumps(metrics),
                        report_json=json.dumps({"validation": report}),
                        is_synthetic=is_synthetic))
    db.flush()
    return version


def prediction_for(db: Session, student: User) -> dict:
    features = compute_features(db, student)
    version = deployed_version(db, "performance_prediction")
    if version is not None:
        artifact = load_artifact(version)
        if artifact:
            value = predict_row(artifact, features)
            return {"status": "DEPLOYED", "status_label": "Model Deployed",
                    "prediction": round(max(0.0, min(100.0, value)), 1),
                    "model_version": version.version,
                    "detail": "Predicted target_percent from your current features.",
                    "features_available": features}
    metadata = db.scalar(select(ModelMetadata).where(
        ModelMetadata.name == "performance_prediction"))
    latest = None
    if metadata:
        latest = db.scalar(select(ModelVersion).where(
            ModelVersion.model_id == metadata.id,
            ModelVersion.status.in_(("TRAINED", "EVALUATED", "APPROVED",
                                     "DEPLOYED", "RETIRED", "ARCHIVED")))
            .order_by(ModelVersion.created_at.desc()))
    if latest is not None and latest.status == "DEPLOYED":
        # Deployed record exists but artifact failed verification above.
        return {"status": "MODEL_UNAVAILABLE",
                "status_label": "Model Unavailable",
                "prediction": None,
                "detail": "A deployed model exists but its artifact could not "
                          "be verified, so no prediction is shown.",
                "features_available": features}
    if latest is not None and latest.status == "RETIRED":
        return {"status": "MODEL_RETIRED", "status_label": "Model Retired",
                "prediction": None,
                "detail": "The performance model was retired, so no "
                          "prediction is shown. Your real features are shown; "
                          "no score is invented.",
                "features_available": features}
    detail = ("A model version exists but is not deployed, so no prediction "
              "is shown." if latest and latest.status != "ARCHIVED" else
              "No performance model has been trained on real data and deployed. "
              "Your real features are shown; no score is invented.")
    return {"status": "NOT_TRAINED", "status_label": "Model Not Trained",
            "prediction": None, "detail": detail, "features_available": features}


# ---------------------------------------------------------------- teacher ---
_DRAFT_TEMPLATES = {
    "lesson_outline": "Lesson outline: {topic}\n1. Learning objectives\n2. Warm-up question\n3. Core concept with a worked example\n4. Guided practice\n5. Independent practice\n6. Exit ticket / recap",
    "course_description": "Course description draft: This course covers {topic} step by step, with concept building, guided practice and assessment preparation. Suitable for {level} learners.",
    "quiz_questions": "Quiz draft on {topic} (add options + answer key yourself):\n1. Define the key idea of {topic}.\n2. Apply {topic} to a simple example.\n3. Spot the common mistake in a worked example.\n4. Compare {topic} with a related concept.\n5. Solve a mixed practice problem.",
    "announcement": "Announcement draft: Dear students, our next focus is {topic}. Please review the previous lesson and bring your questions to class.",
}


def teacher_draft(payload) -> dict:
    language = detect_language(payload.topic, payload.language)
    provider = get_llm_provider()
    if provider.configured:
        try:
            result = provider.complete([
                {"role": "system", "content":
                 "Draft teaching material for a teacher to review and edit. "
                 "Do not present it as final or graded content."},
                {"role": "user", "content":
                 f"Kind: {payload.kind}\nTopic: {payload.topic}\n"
                 f"Level: {payload.level or 'general'}\nLanguage: {language}"}])
            if result.text:
                return {"draft": result.text, "mode": "llm",
                        "provider_status": "Model Available",
                        "label": "AI-assisted draft — review before use",
                        "language": language}
        except (LLMNotConfigured, LLMProviderError):
            pass
    draft = _DRAFT_TEMPLATES[payload.kind].format(
        topic=payload.topic, level=payload.level or "your")
    return {"draft": draft, "mode": "deterministic_fallback",
            "provider_status": provider.status()["status_label"],
            "label": ("Template draft (AI provider unavailable) — review before use"
                      if provider.configured else
                      "Template draft (AI provider not configured) — review before use"),
            "language": language}


def teacher_insights(db: Session, teacher: User) -> dict:
    """Own students only, aggregates only. No wellbeing/screening data."""
    profile = teacher.teacher_profile
    if profile is None:
        raise HTTPException(404, "Teacher profile not found")
    courses = db.scalars(select(TeacherService).where(
        TeacherService.teacher_id == profile.id)).all()
    course_progress, student_ids = [], set()
    for course in courses:
        enrollments = db.scalars(select(Enrollment).where(
            Enrollment.course_service_id == course.id,
            Enrollment.status.in_((EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED)))).all()
        student_ids.update(e.student_id for e in enrollments)
        lessons = db.scalars(select(Lesson).join(
            CourseModule, Lesson.module_id == CourseModule.id).where(
            CourseModule.course_service_id == course.id)).all()
        percents = []
        for enr in enrollments:
            if not lessons:
                continue
            done = int(db.scalar(select(func.count()).select_from(LessonProgress).where(
                LessonProgress.student_id == enr.student_id,
                LessonProgress.lesson_id.in_([lesson.id for lesson in lessons]),
                LessonProgress.completed.is_(True))) or 0)
            percents.append(100 * done / len(lessons))
        course_progress.append({
            "course_id": course.id, "title": course.title,
            "students": len(enrollments),
            # Suppress small-cohort averages: with <3 students an average
            # would reveal an individual's exact progress.
            "average_progress_percent": round(sum(percents) / len(percents), 1)
            if len(percents) >= 3 else None})
    assessments = db.scalars(select(Assessment).where(
        Assessment.created_by == teacher.id)).all()
    assessment_averages = []
    for assessment in assessments:
        attempts = db.scalars(select(AssessmentAttempt).where(
            AssessmentAttempt.assessment_id == assessment.id,
            AssessmentAttempt.status == AttemptStatus.SUBMITTED)).all()
        student_ids.update(a.student_id for a in attempts)
        percents = [a.percent for a in attempts if a.percent is not None]
        assessment_averages.append({
            "assessment_id": assessment.id, "title": assessment.title,
            "attempts": len(attempts),
            "average_percent": round(sum(percents) / len(percents), 1)
            if len(percents) >= 3 else None})
    return {"students_count": len(student_ids),
            "course_progress": course_progress,
            "assessment_averages": assessment_averages,
            "note": "Aggregates for your own courses/assessments only. "
                    "Wellbeing/screening data is never included."}
