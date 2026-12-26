"""Phase 07 AI assistant API — /api/v1/phase07 (see docs/PHASE07_AUDIT.md
for the contract). Errors: standard FastAPI detail; 403 policy/ownership,
429 daily quota."""
import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import (APIRouter, Depends, File, Form, HTTPException, Query,
                     UploadFile)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import get_current_user, require_roles
from app.core.storage import get_storage
from app.db.models import Role, TeacherService, User
from app.db.models_phase06 import Assignment
from app.db.models_phase07 import (AiConfig, AiUsageRecord,
                                  AssignmentAiPolicy, CourseAiSettings,
                                  KnowledgeChunk, KnowledgeDocument,
                                  PracticeAttempt, PracticeQuestion,
                                  PracticeSet, StudyMaterial)
from app.db.models_phase2 import AiConversation, CourseModule, Lesson, XpEvent
from app.db.models_phase3 import AiFeedback, AiMessage
from app.db.session import get_db
from app.modules.ai.router import ai_rate_limit
from app.modules.phase06.common import get_course, is_owner
from app.modules.phase07 import knowledge as kb
from app.modules.phase07 import service as svc
from app.modules.phase07.embeddings_api import embedding_status

router = APIRouter(prefix="/phase07", tags=["phase07-ai-assistant"])
learner = require_roles(Role.STUDENT, Role.TEACHER, Role.ADMIN)
teacher_or_admin = require_roles(Role.TEACHER, Role.ADMIN)
admin_only = require_roles(Role.ADMIN)

# Canonical values are what the frontend sends; these aliases keep older
# clients working (integration alignment, Phase 07 QA).
STUDY_TYPE_ALIASES = {"study_notes": "notes", "study_note": "notes",
                      "mind_map_outline": "outline", "mind_map": "outline"}
DIFFICULTY_ALIASES = {"easy": "beginner", "medium": "intermediate",
                      "hard": "advanced"}
POLICY_ALIASES = {"guidance_only": "concepts_only",
                  "guidance": "concepts_only", "concepts": "concepts_only"}
FEATURE_ALIASES = {"study_tools": "study", "code_help": "programming"}
MODE_ALIASES = {"simple_explanation": "simple", "step-by-step": "step_by_step",
                "example-based": "example_based"}


def _iso(dt):
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _feature(db, name):
    if not svc.config_features(svc.get_config(db)).get(name, True):
        raise HTTPException(403, f"AI feature '{name}' is disabled by admin")


def _quota(db, user):
    state = svc.quota_state(db, user)
    if state["remaining"] <= 0:
        raise HTTPException(
            429, f"Daily AI quota reached ({state['daily_limit']} requests). "
                 "Try again tomorrow.")
    return state


def _check_course_access(db, user, course_id):
    if not course_id:
        return None
    course = get_course(db, course_id)
    if user.role == Role.ADMIN or is_owner(course, user) \
            or course_id in kb.enrolled_course_ids(db, user.id):
        return course
    raise HTTPException(403, "You are not enrolled in this course")


def _check_lesson_access(db, user, lesson_id, course_id=None):
    if not lesson_id:
        return None
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(404, "Lesson not found")
    module = db.get(CourseModule, lesson.module_id)
    lesson_course = module.course_service_id if module else None
    if course_id and lesson_course != course_id:
        raise HTTPException(400, "Lesson does not belong to this course")
    _check_course_access(db, user, lesson_course)
    return lesson_course


# --------------------------------------------------------------------- status
@router.get("/status")
def status(db: Session = Depends(get_db),
           user: User = Depends(get_current_user)):
    config = svc.get_config(db)
    db.commit()
    return {"llm": svc.llm_status(), "embedding": embedding_status(),
            "features": svc.config_features(config),
            "quota": svc.quota_state(db, user)}


@router.get("/context")
def context(db: Session = Depends(get_db), user: User = Depends(learner)):
    ctx = svc.student_context(db, user)
    ctx.pop("goal", None)
    return ctx


# --------------------------------------------------------------- conversations
class ConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    course_id: str | None = None


class ConversationPatch(BaseModel):
    title: str = Field(min_length=1, max_length=200)


def _own_conversation(db, user, conversation_id) -> AiConversation:
    conv = db.get(AiConversation, conversation_id)
    if conv is None or conv.source != "phase07":
        raise HTTPException(404, "Conversation not found")
    if conv.user_id != user.id:
        raise HTTPException(403, "This conversation belongs to another user")
    return conv


def _conversation_item(db, conv):
    count = int(db.scalar(select(func.count()).select_from(AiMessage).where(
        AiMessage.conversation_id == conv.id)) or 0)
    return {"id": conv.id, "title": conv.title or "New conversation",
            "updated_at": _iso(conv.updated_at), "message_count": count,
            "course_id": conv.course_id}


def _message_out(db, message: AiMessage) -> dict:
    feedback = db.scalar(select(AiFeedback).where(
        AiFeedback.message_id == message.id))
    try:
        citations = json.loads(message.citations_json or "[]")
    except (ValueError, TypeError):
        citations = []
    try:
        followups = json.loads(message.followups_json or "[]")
    except (ValueError, TypeError):
        followups = []
    return {"id": message.id, "role": message.role,
            "content": message.content, "agent": message.agent,
            "provider_mode": message.provider_mode,
            "mode_label": message.mode_label, "citations": citations,
            "followups": followups, "created_at": _iso(message.created_at),
            "feedback": (True if feedback and feedback.rating == 1
                         else False if feedback else None)}


@router.get("/conversations")
def list_conversations(q: str | None = Query(default=None),
                       db: Session = Depends(get_db),
                       user: User = Depends(learner)):
    query = select(AiConversation).where(
        AiConversation.user_id == user.id,
        AiConversation.source == "phase07")
    if q:
        like = f"%{q}%"
        query = query.where(or_(
            AiConversation.title.ilike(like),
            AiConversation.id.in_(select(AiMessage.conversation_id).where(
                AiMessage.content.ilike(like)))))
    convs = db.scalars(query.order_by(
        AiConversation.updated_at.desc()).limit(100)).all()
    return {"items": [_conversation_item(db, c) for c in convs]}


@router.post("/conversations", status_code=201)
def create_conversation(body: ConversationIn, db: Session = Depends(get_db),
                        user: User = Depends(learner)):
    _check_course_access(db, user, body.course_id)
    conv = AiConversation(user_id=user.id, title=body.title or "New conversation",
                          course_id=body.course_id, source="phase07")
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _conversation_item(db, conv)


@router.get("/conversations/{conversation_id}")
def conversation_detail(conversation_id: str, db: Session = Depends(get_db),
                        user: User = Depends(learner)):
    conv = _own_conversation(db, user, conversation_id)
    messages = db.scalars(select(AiMessage).where(
        AiMessage.conversation_id == conv.id)
        .order_by(AiMessage.created_at, AiMessage.id)).all()
    return {"id": conv.id, "title": conv.title or "New conversation",
            "course_id": conv.course_id,
            "messages": [_message_out(db, m) for m in messages]}


@router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id: str, body: ConversationPatch,
                        db: Session = Depends(get_db),
                        user: User = Depends(learner)):
    conv = _own_conversation(db, user, conversation_id)
    conv.title = body.title
    db.commit()
    return _conversation_item(db, conv)


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, db: Session = Depends(get_db),
                        user: User = Depends(learner)):
    conv = _own_conversation(db, user, conversation_id)
    db.delete(conv)  # messages cascade via FK
    db.commit()
    return {"deleted": True, "id": conversation_id}


@router.post("/conversations/{conversation_id}/clear")
def clear_conversation(conversation_id: str, db: Session = Depends(get_db),
                       user: User = Depends(learner)):
    conv = _own_conversation(db, user, conversation_id)
    for message in db.scalars(select(AiMessage).where(
            AiMessage.conversation_id == conv.id)).all():
        db.delete(message)
    db.commit()
    return _conversation_item(db, conv)


# ----------------------------------------------------------------------- chat
class ChatIn(BaseModel):
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=8000)
    mode: str = "beginner"
    course_id: str | None = None
    assignment_id: str | None = None
    code: str | None = Field(default=None, max_length=20000)
    language: str | None = Field(default=None, max_length=40)


def _validate_chat_scope(db, user, body: ChatIn):
    body.mode = MODE_ALIASES.get(body.mode, body.mode)
    if body.mode not in svc.MODES:
        raise HTTPException(400, f"mode must be one of {list(svc.MODES)}")
    course_id = body.course_id
    if body.assignment_id:
        assignment = db.get(Assignment, body.assignment_id)
        if assignment is None:
            raise HTTPException(404, "Assignment not found")
        _check_course_access(db, user, assignment.course_service_id)
        course_id = course_id or assignment.course_service_id
    _check_course_access(db, user, course_id)
    return course_id


@router.post("/chat", dependencies=[Depends(ai_rate_limit("phase07-chat"))])
def chat(body: ChatIn, db: Session = Depends(get_db),
         user: User = Depends(learner)):
    _feature(db, "chat")
    if body.code:
        _feature(db, "programming")
    if body.assignment_id:
        _feature(db, "assignment_guidance")
    course_id = _validate_chat_scope(db, user, body)
    if body.assignment_id and \
            svc.assignment_policy(db, body.assignment_id) == "not_allowed":
        # Policy block is a 403 (no quota consumed, nothing stored); the UI
        # surfaces this as the assignment-policy message.
        raise HTTPException(
            403, "Your teacher has set AI help to 'not allowed' for this "
                 "assignment, so the assistant cannot help with it here. "
                 "Please work on it yourself and ask your teacher if you "
                 "are stuck on the instructions.")
    _quota(db, user)
    if body.conversation_id:
        conv = _own_conversation(db, user, body.conversation_id)
        if course_id and conv.course_id and conv.course_id != course_id:
            raise HTTPException(400, "Course does not match this conversation")
        course_id = course_id or conv.course_id
    else:
        conv = AiConversation(user_id=user.id, title=body.message[:60],
                              course_id=course_id, source="phase07")
        db.add(conv)
        db.flush()
    result = svc.generate_chat(
        db, user, message=body.message, mode=body.mode, course_id=course_id,
        assignment_id=body.assignment_id, code=body.code,
        language=body.language)
    db.add(AiMessage(conversation_id=conv.id, role="user",
                     content=body.message, mode=body.mode))
    assistant = AiMessage(
        conversation_id=conv.id, role="assistant", content=result["content"],
        mode=body.mode, agent=result["agent"],
        provider_mode=result["provider_mode"],
        mode_label=result["mode_label"],
        citations_json=json.dumps(result["citations"]),
        followups_json=json.dumps(result["followups"]),
        request_json=json.dumps({
            "message": body.message, "mode": body.mode,
            "course_id": course_id, "assignment_id": body.assignment_id,
            "code": body.code, "language": body.language}))
    db.add(assistant)
    conv.updated_at = datetime.now(timezone.utc)
    svc.record_usage(
        db, user, agent=result["agent"], feature="chat",
        provider_mode=result["provider_mode"], started=result["started"],
        course_id=course_id, provider=result.get("provider"),
        model=result.get("model"), prompt_tokens=result.get("prompt_tokens"),
        completion_tokens=result.get("completion_tokens"),
        status="error" if result.get("error") else "ok",
        error=result.get("error"), topic=result["topic"],
        tools=result["tools"])
    db.commit()
    db.refresh(assistant)
    return {"conversation_id": conv.id,
            "message": _message_out(db, assistant),
            "quota": svc.quota_state(db, user)}


@router.post("/messages/{message_id}/regenerate",
             dependencies=[Depends(ai_rate_limit("phase07-chat"))])
def regenerate(message_id: str, db: Session = Depends(get_db),
               user: User = Depends(learner)):
    _feature(db, "chat")
    message = db.get(AiMessage, message_id)
    if message is None:
        raise HTTPException(404, "Message not found")
    conv = _own_conversation(db, user, message.conversation_id)
    if message.role != "assistant" or not message.request_json:
        raise HTTPException(400, "Only assistant answers can be regenerated")
    request = json.loads(message.request_json)
    if request.get("assignment_id") and svc.assignment_policy(
            db, request["assignment_id"]) == "not_allowed":
        raise HTTPException(
            403, "Your teacher has set AI help to 'not allowed' for this "
                 "assignment, so the assistant cannot help with it here.")
    _quota(db, user)
    result = svc.generate_chat(db, user, **request)
    message.content = result["content"]
    message.agent = result["agent"]
    message.provider_mode = result["provider_mode"]
    message.mode_label = result["mode_label"]
    message.citations_json = json.dumps(result["citations"])
    message.followups_json = json.dumps(result["followups"])
    svc.record_usage(
        db, user, agent=result["agent"], feature="chat",
        provider_mode=result["provider_mode"], started=result["started"],
        course_id=request.get("course_id"), provider=result.get("provider"),
        model=result.get("model"), prompt_tokens=result.get("prompt_tokens"),
        completion_tokens=result.get("completion_tokens"),
        status="error" if result.get("error") else "ok",
        error=result.get("error"), topic=result["topic"],
        tools=result["tools"])
    db.commit()
    db.refresh(message)
    return {"message": _message_out(db, message)}


class FeedbackIn(BaseModel):
    helpful: bool


@router.post("/messages/{message_id}/feedback")
def feedback(message_id: str, body: FeedbackIn, db: Session = Depends(get_db),
             user: User = Depends(learner)):
    message = db.get(AiMessage, message_id)
    if message is None:
        raise HTTPException(404, "Message not found")
    _own_conversation(db, user, message.conversation_id)
    row = db.scalar(select(AiFeedback).where(
        AiFeedback.message_id == message_id, AiFeedback.user_id == user.id))
    if row is None:
        row = AiFeedback(message_id=message_id, user_id=user.id,
                         rating=1 if body.helpful else -1)
        db.add(row)
    else:
        row.rating = 1 if body.helpful else -1
    db.commit()
    return {"message_id": message_id, "feedback": body.helpful}


# ---------------------------------------------------------------------- study
class StudyIn(BaseModel):
    type: str
    course_id: str | None = None
    lesson_id: str | None = None
    topic: str | None = Field(default=None, max_length=300)


def _study_out(row: StudyMaterial) -> dict:
    return {"id": row.id, "type": row.type, "title": row.title,
            "content_markdown": row.content_markdown,
            "flashcards": json.loads(row.flashcards_json or "[]"),
            "citations": json.loads(row.citations_json or "[]"),
            "generated_label": row.generated_label,
            "created_at": _iso(row.created_at)}


@router.post("/study/generate", status_code=201,
             dependencies=[Depends(ai_rate_limit("phase07-study"))])
def study_generate(body: StudyIn, db: Session = Depends(get_db),
                   user: User = Depends(learner)):
    _feature(db, "study")
    body.type = STUDY_TYPE_ALIASES.get(body.type, body.type)
    if body.type not in ("summary", "notes", "outline", "flashcards",
                         "terminology", "revision_plan"):
        raise HTTPException(400, "Invalid study material type")
    _check_course_access(db, user, body.course_id)
    lesson_course = _check_lesson_access(db, user, body.lesson_id,
                                         body.course_id)
    course_id = body.course_id or lesson_course
    _quota(db, user)
    result = svc.generate_study(db, user, type_=body.type, course_id=course_id,
                                lesson_id=body.lesson_id, topic=body.topic)
    row = StudyMaterial(
        user_id=user.id, course_id=course_id, lesson_id=body.lesson_id,
        type=body.type, title=result["title"],
        content_markdown=result["content_markdown"],
        flashcards_json=json.dumps(result["flashcards"]),
        citations_json=json.dumps(result["citations"]),
        generated_label=result["generated_label"])
    db.add(row)
    svc.record_usage(
        db, user, agent="learning_assistant", feature="study",
        provider_mode=result["provider_mode"], started=result["started"],
        course_id=course_id, provider=result.get("provider"),
        model=result.get("model"), prompt_tokens=result.get("prompt_tokens"),
        completion_tokens=result.get("completion_tokens"),
        status="error" if result.get("error") else "ok",
        error=result.get("error"), topic=svc.topic_label(body.topic or body.type),
        tools=["retrieve_course_knowledge"])
    db.commit()
    db.refresh(row)
    return _study_out(row)


@router.get("/study")
def study_list(db: Session = Depends(get_db), user: User = Depends(learner)):
    rows = db.scalars(select(StudyMaterial).where(
        StudyMaterial.user_id == user.id)
        .order_by(StudyMaterial.created_at.desc()).limit(100)).all()
    return {"items": [_study_out(r) for r in rows]}


def _own_study(db, user, study_id) -> StudyMaterial:
    row = db.get(StudyMaterial, study_id)
    if row is None:
        raise HTTPException(404, "Study material not found")
    if row.user_id != user.id:
        raise HTTPException(403, "This study material belongs to another user")
    return row


@router.get("/study/{study_id}")
def study_detail(study_id: str, db: Session = Depends(get_db),
                 user: User = Depends(learner)):
    return _study_out(_own_study(db, user, study_id))


@router.delete("/study/{study_id}")
def study_delete(study_id: str, db: Session = Depends(get_db),
                 user: User = Depends(learner)):
    row = _own_study(db, user, study_id)
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": study_id}


# ------------------------------------------------------------------- practice
class PracticeIn(BaseModel):
    topic: str | None = Field(default=None, max_length=300)
    course_id: str | None = None
    lesson_id: str | None = None
    difficulty: str = "beginner"
    count: int = Field(default=5, ge=1, le=20)
    type: str = "mixed"


class PracticeSubmitIn(BaseModel):
    answers: dict[str, object] = {}


@router.post("/practice/generate", status_code=201,
             dependencies=[Depends(ai_rate_limit("phase07-practice"))])
def practice_generate(body: PracticeIn, db: Session = Depends(get_db),
                      user: User = Depends(learner)):
    _feature(db, "practice")
    body.difficulty = DIFFICULTY_ALIASES.get(body.difficulty, body.difficulty)
    if body.difficulty not in ("beginner", "intermediate", "advanced"):
        raise HTTPException(400, "Invalid difficulty")
    if body.type not in ("mixed", "mcq", "true_false", "short_answer",
                         "conceptual"):
        raise HTTPException(400, "Invalid practice type")
    _check_course_access(db, user, body.course_id)
    lesson_course = _check_lesson_access(db, user, body.lesson_id,
                                         body.course_id)
    course_id = body.course_id or lesson_course
    _quota(db, user)
    result = svc.generate_practice(
        db, user, topic=body.topic, course_id=course_id,
        lesson_id=body.lesson_id, difficulty=body.difficulty,
        count=body.count, type_=body.type)
    if not result["questions"]:
        db.rollback()
        raise HTTPException(
            400, "Insufficient authorized course material to generate "
                 "practice questions without inventing content")
    practice = PracticeSet(
        user_id=user.id, course_id=course_id, lesson_id=body.lesson_id,
        title=result["title"], topic=body.topic, difficulty=body.difficulty,
        generated_label=result["generated_label"])
    db.add(practice)
    db.flush()
    questions = []
    for i, q in enumerate(result["questions"]):
        row = PracticeQuestion(
            set_id=practice.id, type=q["type"], prompt=q["prompt"],
            options_json=json.dumps(q["options"]),
            correct_answer=q["correct_answer"],
            explanation=q["explanation"], topic=q.get("topic"),
            sort_order=i)
        db.add(row)
        db.flush()
        questions.append({"id": row.id, "type": row.type,
                          "prompt": row.prompt,
                          "options": json.loads(row.options_json)})
    svc.record_usage(
        db, user, agent="assessment_support", feature="practice",
        provider_mode=result["provider_mode"], started=result["started"],
        course_id=course_id, provider=result.get("provider"),
        model=result.get("model"), prompt_tokens=result.get("prompt_tokens"),
        completion_tokens=result.get("completion_tokens"),
        status="error" if result.get("error") else "ok",
        error=result.get("error"),
        topic=svc.topic_label(body.topic or "practice"),
        tools=["retrieve_course_knowledge"])
    db.commit()
    return {"id": practice.id, "title": practice.title,
            "difficulty": practice.difficulty,
            "generated_label": practice.generated_label,
            "questions": questions}


@router.post("/practice/{set_id}/submit")
def practice_submit(set_id: str, body: PracticeSubmitIn,
                    db: Session = Depends(get_db),
                    user: User = Depends(learner)):
    practice = db.get(PracticeSet, set_id)
    if practice is None:
        raise HTTPException(404, "Practice set not found")
    if practice.user_id != user.id:
        raise HTTPException(403, "This practice set belongs to another user")
    questions = db.scalars(select(PracticeQuestion).where(
        PracticeQuestion.set_id == set_id)
        .order_by(PracticeQuestion.sort_order)).all()
    results, correct, weak = [], 0, []
    for question in questions:
        given = body.answers.get(question.id)
        if isinstance(given, dict):  # tolerate {answer|value|option|text: ...}
            given = next((given[k] for k in
                          ("answer", "value", "option", "text")
                          if given.get(k) is not None), None)
        ok = svc.grade_answer(question.type, question.correct_answer, given)
        correct += int(ok)
        if not ok:
            topic = question.topic or practice.topic or practice.title
            if topic not in weak:
                weak.append(topic)
        results.append({"question_id": question.id, "correct": ok,
                        "explanation": question.explanation,
                        "correct_answer": question.correct_answer})
    total = len(questions)
    score = round(100 * correct / total, 1) if total else 0.0
    # XP via the Phase 05 ledger: once per set, daily-capped.
    xp_awarded = 0
    wanted = correct * 2
    if wanted > 0 and not practice.xp_awarded:
        start = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0)
        earned_today = int(db.scalar(
            select(func.coalesce(func.sum(XpEvent.points), 0)).where(
                XpEvent.student_id == user.id,
                XpEvent.action == "phase07_practice",
                XpEvent.created_at >= start)) or 0)
        cap = max(0, get_settings().phase07_practice_xp_daily_cap)
        xp_awarded = max(0, min(wanted, cap - earned_today))
        if xp_awarded > 0:
            from app.modules.phase05.xp import award
            outcome = award(db, user.id, "phase07_practice",
                            f"phase07-practice:{practice.id}",
                            detail="AI practice set completed",
                            points=xp_awarded, source_type="ai_practice",
                            source_id=practice.id)
            xp_awarded = outcome["points"] if outcome["awarded"] else 0
    practice.xp_awarded = practice.xp_awarded or xp_awarded
    practice.submitted_at = datetime.now(timezone.utc)
    db.add(PracticeAttempt(
        set_id=practice.id, user_id=user.id,
        answers_json=json.dumps(body.answers, default=str),
        score_percent=score, correct=correct, total=total,
        xp_awarded=xp_awarded, weak_areas_json=json.dumps(weak)))
    db.commit()
    return {"score_percent": score, "correct": correct, "total": total,
            "xp_awarded": xp_awarded, "results": results,
            "weak_areas": weak}


# ------------------------------------------------------------------- insights
@router.get("/insights")
def insights(db: Session = Depends(get_db), user: User = Depends(learner)):
    _feature(db, "insights")
    _quota(db, user)
    import time as _time
    started = _time.monotonic()
    result = svc.compute_insights(db, user)
    svc.record_usage(db, user, agent="learning_insights", feature="insights",
                     provider_mode="computed", started=started,
                     tools=svc.ALLOWLISTED_TOOLS["learning_insights"])
    db.commit()
    return result


# -------------------------------------------------------------------- teacher
def _teacher_course(db, user, course_id) -> TeacherService:
    course = get_course(db, course_id)
    if user.role != Role.ADMIN and not is_owner(course, user):
        raise HTTPException(403, "Only the course owner can do this")
    return course


def _knowledge_out(db, doc: KnowledgeDocument) -> dict:
    count = int(db.scalar(select(func.count()).select_from(KnowledgeChunk)
                          .where(KnowledgeChunk.document_id == doc.id)) or 0)
    return {"id": doc.id, "title": doc.title, "source_type": doc.source_type,
            "original_filename": doc.original_filename,
            "ai_accessible": doc.ai_accessible, "status": doc.status,
            "error": doc.error, "chunk_count": count,
            "created_at": _iso(doc.created_at)}


@router.get("/teacher/courses/{course_id}/knowledge")
def teacher_knowledge_list(course_id: str, db: Session = Depends(get_db),
                           user: User = Depends(teacher_or_admin)):
    _teacher_course(db, user, course_id)
    docs = db.scalars(select(KnowledgeDocument).where(
        KnowledgeDocument.course_id == course_id)
        .order_by(KnowledgeDocument.created_at.desc())).all()
    return {"items": [_knowledge_out(db, d) for d in docs]}


@router.post("/teacher/courses/{course_id}/knowledge", status_code=201)
async def teacher_knowledge_upload(
        course_id: str, file: UploadFile = File(...),
        title: str | None = Form(default=None),
        ai_accessible: bool = Form(default=True),
        db: Session = Depends(get_db),
        user: User = Depends(teacher_or_admin)):
    course = _teacher_course(db, user, course_id)
    filename = file.filename or "upload"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in (".pdf", ".txt", ".md", ".markdown", ".pptx", ".docx"):
        raise HTTPException(415, "Upload PDF, TXT, MD, PPTX or DOCX")
    max_bytes = get_settings().ai_max_document_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, "File exceeds size limit")
    if not data:
        raise HTTPException(400, "Empty file")
    key = get_storage().save("ai-knowledge", data, ext)
    doc = KnowledgeDocument(
        course_id=course.id, owner_id=user.id,
        title=(title or filename)[:300], source_type="teacher_upload",
        source_ref=str(uuid.uuid4()), visibility="course",
        ai_accessible=ai_accessible, status="pending", storage_key=key,
        original_filename=filename, content_type=file.content_type,
        size_bytes=len(data))
    db.add(doc)
    db.flush()
    kb.index_upload(db, doc, data)  # failed status is honest, still 201
    audit(db, user, "phase07.knowledge_upload", "ai_knowledge_document",
          doc.id, f"course={course.id} status={doc.status}")
    db.commit()
    db.refresh(doc)
    return _knowledge_out(db, doc)


def _teacher_doc(db, user, doc_id) -> KnowledgeDocument:
    doc = db.get(KnowledgeDocument, doc_id)
    if doc is None:
        raise HTTPException(404, "Knowledge document not found")
    if doc.course_id:
        _teacher_course(db, user, doc.course_id)
    elif user.role != Role.ADMIN and doc.owner_id != user.id:
        raise HTTPException(403, "Only the document owner can do this")
    return doc


class KnowledgePatch(BaseModel):
    ai_accessible: bool


@router.patch("/teacher/knowledge/{doc_id}")
def teacher_knowledge_patch(doc_id: str, body: KnowledgePatch,
                            db: Session = Depends(get_db),
                            user: User = Depends(teacher_or_admin)):
    doc = _teacher_doc(db, user, doc_id)
    doc.ai_accessible = body.ai_accessible
    db.commit()
    return _knowledge_out(db, doc)


@router.delete("/teacher/knowledge/{doc_id}")
def teacher_knowledge_delete(doc_id: str, db: Session = Depends(get_db),
                             user: User = Depends(teacher_or_admin)):
    doc = _teacher_doc(db, user, doc_id)
    if doc.storage_key:
        get_storage().delete("ai-knowledge", doc.storage_key)
    db.delete(doc)
    db.commit()
    return {"deleted": True, "id": doc_id}


@router.post("/teacher/knowledge/{doc_id}/reindex")
def teacher_knowledge_reindex(doc_id: str, db: Session = Depends(get_db),
                              user: User = Depends(teacher_or_admin)):
    doc = _teacher_doc(db, user, doc_id)
    if doc.source_type in kb.COURSE_SOURCE_TYPES and doc.course_id:
        course = get_course(db, doc.course_id)
        kb.reindex_course(db, course)
        db.commit()
        refreshed = db.get(KnowledgeDocument, doc_id)
        if refreshed is None:
            raise HTTPException(404, "Source no longer exists; document removed")
        return _knowledge_out(db, refreshed)
    if not doc.storage_key:
        raise HTTPException(400, "Document has no stored file to reindex")
    try:
        data = get_storage().read("ai-knowledge", doc.storage_key)
    except HTTPException:
        doc.status, doc.error = "failed", "stored file is missing"
        db.commit()
        return _knowledge_out(db, doc)
    kb.index_upload(db, doc, data)
    db.commit()
    db.refresh(doc)
    return _knowledge_out(db, doc)


@router.post("/teacher/courses/{course_id}/reindex-course")
def teacher_reindex_course(course_id: str, db: Session = Depends(get_db),
                           user: User = Depends(teacher_or_admin)):
    course = _teacher_course(db, user, course_id)
    result = kb.reindex_course(db, course)
    audit(db, user, "phase07.reindex_course", "teacher_service", course.id,
          f"indexed_docs={result['indexed_docs']} chunks={result['chunks']}")
    db.commit()
    return result


class CourseAiSettingsIn(BaseModel):
    instructions: str | None = Field(default=None, max_length=2000)
    enabled: bool = True


@router.get("/teacher/courses/{course_id}/ai-settings")
def teacher_ai_settings_get(course_id: str, db: Session = Depends(get_db),
                            user: User = Depends(teacher_or_admin)):
    _teacher_course(db, user, course_id)
    row = db.scalar(select(CourseAiSettings).where(
        CourseAiSettings.course_id == course_id))
    return {"instructions": row.instructions if row else None,
            "enabled": row.enabled if row else True}


@router.put("/teacher/courses/{course_id}/ai-settings")
def teacher_ai_settings_put(course_id: str, body: CourseAiSettingsIn,
                            db: Session = Depends(get_db),
                            user: User = Depends(teacher_or_admin)):
    _teacher_course(db, user, course_id)
    row = db.scalar(select(CourseAiSettings).where(
        CourseAiSettings.course_id == course_id))
    if row is None:
        row = CourseAiSettings(course_id=course_id)
        db.add(row)
    row.instructions, row.enabled = body.instructions, body.enabled
    db.commit()
    return {"instructions": row.instructions, "enabled": row.enabled}


@router.get("/teacher/courses/{course_id}/faq")
def teacher_faq(course_id: str, db: Session = Depends(get_db),
                user: User = Depends(teacher_or_admin)):
    """Aggregates only: a topic appears only at >=3 distinct students or
    >=5 asks. No individual conversations or message text, ever."""
    _teacher_course(db, user, course_id)
    rows = db.execute(
        select(AiUsageRecord.topic, func.count().label("asks"),
               func.count(func.distinct(AiUsageRecord.user_id)).label("students"))
        .where(AiUsageRecord.course_id == course_id,
               AiUsageRecord.feature == "chat",
               AiUsageRecord.topic.is_not(None))
        .group_by(AiUsageRecord.topic)).all()
    items = [{"topic": topic, "count": int(asks),
              "student_count": int(students)}
             for topic, asks, students in rows
             if students >= 3 or asks >= 5]
    items.sort(key=lambda i: -i["count"])
    return {"items": items,
            "threshold": {"min_students": 3, "min_asks": 5}}


@router.get("/teacher/courses/{course_id}/usage")
def teacher_usage(course_id: str, db: Session = Depends(get_db),
                  user: User = Depends(teacher_or_admin)):
    _teacher_course(db, user, course_id)
    base = select(AiUsageRecord).where(AiUsageRecord.course_id == course_id)
    total = int(db.scalar(select(func.count()).select_from(
        AiUsageRecord).where(AiUsageRecord.course_id == course_id)) or 0)
    tokens = int(db.scalar(select(func.coalesce(
        func.sum(AiUsageRecord.prompt_tokens), 0) + func.coalesce(
        func.sum(AiUsageRecord.completion_tokens), 0)).where(
        AiUsageRecord.course_id == course_id)) or 0)
    errors = int(db.scalar(select(func.count()).select_from(AiUsageRecord)
                           .where(AiUsageRecord.course_id == course_id,
                                  AiUsageRecord.status == "error")) or 0)
    by_agent = [{"agent": agent, "count": int(count)} for agent, count in
                db.execute(select(AiUsageRecord.agent, func.count())
                           .where(AiUsageRecord.course_id == course_id)
                           .group_by(AiUsageRecord.agent)).all()]
    since = datetime.now(timezone.utc) - timedelta(days=30)
    by_day_map: dict[str, int] = {}
    for (created,) in db.execute(select(AiUsageRecord.created_at).where(
            AiUsageRecord.course_id == course_id,
            AiUsageRecord.created_at >= since)).all():
        day = (created if created.tzinfo else
               created.replace(tzinfo=timezone.utc)).date().isoformat()
        by_day_map[day] = by_day_map.get(day, 0) + 1
    unique_students = int(db.scalar(select(func.count(func.distinct(
        AiUsageRecord.user_id))).where(
        AiUsageRecord.course_id == course_id)) or 0)
    return {"total_requests": total, "total_tokens": tokens,
            "unique_students": unique_students,
            "errors": errors, "by_agent": by_agent,
            "by_day": [{"date": d, "count": c}
                       for d, c in sorted(by_day_map.items())]}


class AssignmentPolicyIn(BaseModel):
    policy: str


@router.put("/teacher/assignments/{assignment_id}/ai-policy")
def teacher_assignment_policy(assignment_id: str, body: AssignmentPolicyIn,
                              db: Session = Depends(get_db),
                              user: User = Depends(teacher_or_admin)):
    body.policy = POLICY_ALIASES.get(body.policy, body.policy)
    if body.policy not in ("allowed", "concepts_only", "not_allowed"):
        raise HTTPException(400, "Invalid AI policy")
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(404, "Assignment not found")
    _teacher_course(db, user, assignment.course_service_id)
    row = db.scalar(select(AssignmentAiPolicy).where(
        AssignmentAiPolicy.assignment_id == assignment_id))
    if row is None:
        row = AssignmentAiPolicy(assignment_id=assignment_id)
        db.add(row)
    row.policy, row.set_by = body.policy, user.id
    audit(db, user, "phase07.assignment_policy", "assignment", assignment_id,
          body.policy)
    db.commit()
    return {"assignment_id": assignment_id, "policy": row.policy}


# ---------------------------------------------------------------------- admin
class AiConfigIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # keys can never be posted here
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=64, le=8000)
    daily_quota: int | None = Field(default=None, ge=1, le=100000)
    daily_limit: int | None = Field(default=None, ge=1, le=100000)
    features: dict[str, bool] | None = None


def _admin_config_out(db) -> dict:
    config = svc.get_config(db)
    llm = svc.llm_status()
    return {"llm": {"configured": llm["configured"],
                    "provider": llm["provider"], "model": llm["model"]},
            "embedding": embedding_status(),
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "daily_quota": config.daily_quota,
            "daily_limit": config.daily_quota,
            "features": svc.config_features(config)}


@router.get("/admin/ai-config")
def admin_config_get(db: Session = Depends(get_db),
                     user: User = Depends(admin_only)):
    out = _admin_config_out(db)
    db.commit()
    return out


@router.put("/admin/ai-config")
def admin_config_put(body: AiConfigIn, db: Session = Depends(get_db),
                     user: User = Depends(admin_only)):
    config = svc.get_config(db)
    if body.temperature is not None:
        config.temperature = body.temperature
    if body.max_tokens is not None:
        config.max_tokens = body.max_tokens
    quota = body.daily_quota if body.daily_quota is not None \
        else body.daily_limit
    if quota is not None:
        config.daily_quota = quota
    if body.features is not None:
        body.features = {FEATURE_ALIASES.get(k, k): v
                         for k, v in body.features.items()}
        unknown = set(body.features) - set(svc.FEATURES)
        if unknown:
            raise HTTPException(400, f"Unknown features: {sorted(unknown)}")
        merged = svc.config_features(config)
        merged.update(body.features)
        config.features_json = json.dumps(merged)
    audit(db, user, "phase07.ai_config_update", "ai_config", "default",
          "non-secret fields only")
    db.commit()
    return _admin_config_out(db)


@router.get("/admin/usage")
def admin_usage(db: Session = Depends(get_db),
                user: User = Depends(admin_only)):
    requests = int(db.scalar(select(func.count()).select_from(
        AiUsageRecord)) or 0)
    tokens = int(db.scalar(select(func.coalesce(
        func.sum(AiUsageRecord.prompt_tokens), 0) + func.coalesce(
        func.sum(AiUsageRecord.completion_tokens), 0))) or 0)
    errors = int(db.scalar(select(func.count()).select_from(AiUsageRecord)
                           .where(AiUsageRecord.status == "error")) or 0)
    avg_latency = db.scalar(select(func.avg(AiUsageRecord.latency_ms)))
    by_agent = [{"agent": agent, "count": int(count)} for agent, count in
                db.execute(select(AiUsageRecord.agent, func.count())
                           .group_by(AiUsageRecord.agent)).all()]
    since = datetime.now(timezone.utc) - timedelta(days=30)
    by_day_map: dict[str, int] = {}
    for (created,) in db.execute(select(AiUsageRecord.created_at).where(
            AiUsageRecord.created_at >= since)).all():
        day = (created if created.tzinfo else
               created.replace(tzinfo=timezone.utc)).date().isoformat()
        by_day_map[day] = by_day_map.get(day, 0) + 1
    return {"totals": {"requests": requests, "tokens": tokens,
                       "errors": errors,
                       "avg_latency_ms": round(float(avg_latency), 1)
                       if avg_latency is not None else 0},
            "by_agent": by_agent,
            "by_day": [{"date": d, "count": c}
                       for d, c in sorted(by_day_map.items())]}


@router.get("/admin/errors")
def admin_errors(db: Session = Depends(get_db),
                 user: User = Depends(admin_only)):
    rows = db.scalars(select(AiUsageRecord).where(
        AiUsageRecord.status == "error")
        .order_by(AiUsageRecord.created_at.desc()).limit(50)).all()
    return {"items": [{"id": r.id, "agent": r.agent, "feature": r.feature,
                       "error": r.error, "provider_mode": r.provider_mode,
                       "created_at": _iso(r.created_at)} for r in rows]}


@router.get("/admin/index-health")
def admin_index_health(db: Session = Depends(get_db),
                       user: User = Depends(admin_only)):
    documents = int(db.scalar(select(func.count()).select_from(
        KnowledgeDocument)) or 0)
    chunks = int(db.scalar(select(func.count()).select_from(
        KnowledgeChunk)) or 0)
    by_status = {status: int(count) for status, count in db.execute(
        select(KnowledgeDocument.status, func.count())
        .group_by(KnowledgeDocument.status)).all()}
    failed = db.scalars(select(KnowledgeDocument).where(
        KnowledgeDocument.status == "failed")
        .order_by(KnowledgeDocument.created_at.desc()).limit(50)).all()
    return {"documents": documents, "chunks": chunks,
            "failed": [{"id": d.id, "title": d.title,
                        "source_type": d.source_type, "error": d.error,
                        "course_id": d.course_id} for d in failed],
            "by_status": by_status}
