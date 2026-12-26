"""Phase 06 LMS assignments + course quizzes (quizzes extend the existing
Assessment tables; correct answers are never serialized to students before
their attempt is graded and results visibility allows it)."""
import json
from datetime import timedelta

from fastapi import (APIRouter, Depends, File, Form, HTTPException, UploadFile)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import get_current_user, require_roles
from app.core.phase2 import log_activity, rate_limit
from app.core.storage import get_storage
from app.db.models import Role, TeacherService, User
from app.db.models_phase06 import Assignment, AssignmentSubmission
from app.db.models_phase2 import (Assessment, AssessmentAttempt,
                                  AssessmentQuestion, AssessmentResponse,
                                  AttemptStatus, CourseModule, Difficulty,
                                  Enrollment, EnrollmentStatus, LessonMaterial)
from app.db.session import get_db
from app.modules.phase06.common import (
    MATERIAL_EXTENSIONS, award_lms_xp, aware, can_access_content,
    enrollment_access, evaluate_completion, file_download, get_course, iso,
    notify_enrolled, now, read_private, read_validated_upload, require_owner,
    require_owner_or_admin, sanitize_text)
from app.modules.phase06.schemas import (AssignmentIn, AssignmentUpdateIn,
                                         EvaluateIn, FeedbackIn, QuizGradeIn,
                                         QuizIn, QuizQuestionIn, QuizSubmitIn,
                                         QuizUpdateIn)

router = APIRouter(prefix="/lms", tags=["lms-assignments-quizzes"])
student_only = require_roles(Role.STUDENT)
teacher_only = require_roles(Role.TEACHER)

ASSIGNMENT_FORMATS = {e.lstrip(".") for e in MATERIAL_EXTENSIONS} | {"zip"}


# -------------------------------------------------------------- assignments --
def _formats(raw: list[str]) -> list[str]:
    formats = [f.strip().lower().lstrip(".") for f in raw if f.strip()]
    bad = [f for f in formats if f not in ASSIGNMENT_FORMATS or f == "zip"]
    if bad:
        raise HTTPException(
            400, f"Unsupported allowed_formats: {bad}; allowed: "
                 f"{sorted(ASSIGNMENT_FORMATS - {'zip'})}")
    return formats


def assignment_out(a: Assignment, submission: AssignmentSubmission | None = None,
                   include_submission: bool = False) -> dict:
    data = {"id": a.id, "course_id": a.course_service_id, "module_id": a.module_id,
            "title": a.title, "instructions": a.instructions,
            "deadline": iso(a.deadline), "max_marks": a.max_marks,
            "allowed_formats": json.loads(a.allowed_formats_json or "[]"),
            "submission_type": a.submission_type,
            "allow_update_before_deadline": a.allow_update_before_deadline,
            "status": a.status, "reference_material_id": a.reference_material_id,
            "is_demo": a.is_demo, "created_at": iso(a.created_at)}
    if include_submission:
        data["my_submission"] = submission_out(submission) if submission else None
        data["my_status"] = display_status(submission)
    return data


def display_status(submission: AssignmentSubmission | None) -> str:
    if submission is None:
        return "pending"
    if submission.status == "submitted" and submission.is_late:
        return "late"
    return submission.status


def submission_out(s: AssignmentSubmission, student_name: str | None = None) -> dict:
    return {"id": s.id, "assignment_id": s.assignment_id, "student_id": s.student_id,
            "student_name": student_name, "text_body": s.text_body,
            "original_filename": s.original_filename,
            "content_type": s.content_type, "size_bytes": s.size_bytes,
            "has_file": bool(s.storage_key),
            "download_url": (f"/api/v1/lms/submissions/{s.id}/download"
                             if s.storage_key else None),
            "submitted_at": iso(s.submitted_at), "is_late": s.is_late,
            "status": s.status, "display_status": display_status(s),
            "marks": s.marks, "feedback": s.feedback,
            "evaluated_at": iso(s.evaluated_at)}


def _get_assignment(db: Session, assignment_id: str) -> Assignment:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(404, "Assignment not found")
    return assignment


def _my_submission(db: Session, assignment_id: str,
                   student_id: str) -> AssignmentSubmission | None:
    return db.scalar(select(AssignmentSubmission).where(
        AssignmentSubmission.assignment_id == assignment_id,
        AssignmentSubmission.student_id == student_id))


@router.post("/courses/{course_id}/assignments", status_code=201)
def create_assignment(course_id: str, payload: AssignmentIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    if payload.module_id:
        module = db.get(CourseModule, payload.module_id)
        if module is None or module.course_service_id != course.id:
            raise HTTPException(404, "Module not found")
    if payload.reference_material_id:
        material = db.get(LessonMaterial, payload.reference_material_id)
        if material is None or material.course_service_id != course.id:
            raise HTTPException(400, "reference_material_id must be a material "
                                     "of this course")
    assignment = Assignment(
        course_service_id=course.id, module_id=payload.module_id,
        title=payload.title, instructions=sanitize_text(payload.instructions),
        deadline=aware(payload.deadline), max_marks=payload.max_marks,
        allowed_formats_json=json.dumps(_formats(payload.allowed_formats)),
        submission_type=payload.submission_type,
        allow_update_before_deadline=payload.allow_update_before_deadline,
        status="published" if payload.publish else "draft",
        reference_material_id=payload.reference_material_id)
    db.add(assignment)
    db.flush()
    if payload.publish:
        notify_enrolled(db, course, "assignment", "New assignment",
                        f"'{payload.title}' is due {iso(assignment.deadline)}.",
                        f"/courses/{course.id}")
    audit(db, user, "lms.assignment_create", "assignment", assignment.id)
    db.commit()
    db.refresh(assignment)
    return assignment_out(assignment)


@router.get("/courses/{course_id}/assignments")
def list_assignments(course_id: str, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    if not can_access_content(db, course, user):
        raise HTTPException(403, "Enroll in this course to see its assignments")
    rows = db.scalars(select(Assignment).where(
        Assignment.course_service_id == course.id)
        .order_by(Assignment.deadline)).all()
    owner_or_admin = user.role == Role.ADMIN or (
        course.teacher and course.teacher.user_id == user.id)
    items = []
    for a in rows:
        if not owner_or_admin and a.status != "published":
            continue
        sub = _my_submission(db, a.id, user.id) if user.role == Role.STUDENT else None
        items.append(assignment_out(a, sub, include_submission=user.role == Role.STUDENT))
    return {"items": items, "total": len(items)}


@router.get("/assignments/{assignment_id}")
def assignment_detail(assignment_id: str, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    assignment = _get_assignment(db, assignment_id)
    course = get_course(db, assignment.course_service_id)
    if not can_access_content(db, course, user):
        raise HTTPException(403, "Enroll in this course to see this assignment")
    owner_or_admin = user.role == Role.ADMIN or (
        course.teacher and course.teacher.user_id == user.id)
    if assignment.status != "published" and not owner_or_admin:
        raise HTTPException(404, "Assignment not found")
    sub = _my_submission(db, assignment.id, user.id) if user.role == Role.STUDENT else None
    return assignment_out(assignment, sub,
                          include_submission=user.role == Role.STUDENT)


@router.patch("/assignments/{assignment_id}")
def update_assignment(assignment_id: str, payload: AssignmentUpdateIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    assignment = _get_assignment(db, assignment_id)
    course = get_course(db, assignment.course_service_id)
    require_owner(course, user)
    data = payload.model_dump(exclude_unset=True)
    if data.get("allowed_formats") is not None:
        assignment.allowed_formats_json = json.dumps(
            _formats(data.pop("allowed_formats")))
    if data.get("deadline") is not None:
        assignment.deadline = aware(data.pop("deadline"))
    if data.get("instructions"):
        assignment.instructions = sanitize_text(data.pop("instructions"))
    for key, value in data.items():
        if value is not None:
            setattr(assignment, key, value)
    db.commit()
    return assignment_out(assignment)


@router.delete("/assignments/{assignment_id}")
def delete_assignment(assignment_id: str, db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    assignment = _get_assignment(db, assignment_id)
    course = get_course(db, assignment.course_service_id)
    require_owner(course, user)
    submissions = db.scalar(select(AssignmentSubmission.id).where(
        AssignmentSubmission.assignment_id == assignment.id))
    if submissions:
        assignment.status = "archived"
        db.commit()
        return {"detail": "Assignment archived (submissions exist)",
                "status": "archived"}
    db.delete(assignment)
    db.commit()
    return {"detail": "Assignment deleted", "status": "deleted"}


@router.post("/assignments/{assignment_id}/publish")
def publish_assignment(assignment_id: str, db: Session = Depends(get_db),
                       user: User = Depends(teacher_only)):
    assignment = _get_assignment(db, assignment_id)
    course = get_course(db, assignment.course_service_id)
    require_owner(course, user)
    if assignment.status == "published":
        raise HTTPException(409, "Assignment is already published")
    assignment.status = "published"
    notify_enrolled(db, course, "assignment", "New assignment",
                    f"'{assignment.title}' is due {iso(assignment.deadline)}.",
                    f"/courses/{course.id}")
    audit(db, user, "lms.assignment_publish", "assignment", assignment.id)
    db.commit()
    return assignment_out(assignment)


@router.post("/assignments/{assignment_id}/unpublish")
def unpublish_assignment(assignment_id: str, db: Session = Depends(get_db),
                         user: User = Depends(teacher_only)):
    assignment = _get_assignment(db, assignment_id)
    course = get_course(db, assignment.course_service_id)
    require_owner(course, user)
    assignment.status = "draft"
    db.commit()
    return assignment_out(assignment)


@router.post("/assignments/{assignment_id}/submit",
             dependencies=[Depends(rate_limit("lms-submit", limit=60))])
async def submit_assignment(assignment_id: str,
                            text_body: str | None = Form(default=None),
                            file: UploadFile | None = File(default=None),
                            db: Session = Depends(get_db),
                            user: User = Depends(student_only)):
    assignment = _get_assignment(db, assignment_id)
    course = get_course(db, assignment.course_service_id)
    if assignment.status != "published":
        raise HTTPException(404, "Assignment not found")
    if enrollment_access(db, user.id, course.id) is None:
        raise HTTPException(403, "Enroll in this course to submit assignments")
    has_file = file is not None and bool(file.filename)
    has_text = bool(text_body and text_body.strip())
    if assignment.submission_type == "text" and not has_text:
        raise HTTPException(400, "This assignment requires a text submission")
    if assignment.submission_type == "file" and not has_file:
        raise HTTPException(400, "This assignment requires a file submission")
    if assignment.submission_type == "either" and not (has_text or has_file):
        raise HTTPException(400, "Submit text, a file, or both")
    if text_body and len(text_body) > 50000:
        raise HTTPException(400, "text_body is too long (max 50000 chars)")

    existing = _my_submission(db, assignment.id, user.id)
    late = now() > aware(assignment.deadline)
    if existing:
        if existing.status == "evaluated":
            raise HTTPException(409, "This submission has already been evaluated")
        if existing.status in ("submitted", "under_review"):
            if not assignment.allow_update_before_deadline:
                raise HTTPException(409, "Updating this submission is not allowed")
            if late:
                raise HTTPException(409, "The deadline has passed; updates are closed")
        # revision_required may always resubmit (late flag recomputed).
    file_data = None
    if has_file:
        allowed = json.loads(assignment.allowed_formats_json or "[]")
        extensions = ({"." + f for f in allowed} if allowed
                      else MATERIAL_EXTENSIONS)
        file_data = await read_validated_upload(file, extensions)

    submission = existing or AssignmentSubmission(
        assignment_id=assignment.id, student_id=user.id)
    if has_text or assignment.submission_type == "text":
        submission.text_body = text_body
    if file_data:
        data, ext, _kind = file_data
        if submission.storage_key:
            get_storage().delete("private", submission.storage_key)
        submission.storage_key = get_storage().save("private", data, ext)
        submission.original_filename = (file.filename or "submission")[:255]
        submission.content_type = file.content_type or "application/octet-stream"
        submission.size_bytes = len(data)
    submission.submitted_at = now()
    submission.is_late = late
    submission.status = "submitted"
    submission.marks = None
    submission.feedback = None
    submission.evaluated_by = None
    submission.evaluated_at = None
    if existing is None:
        db.add(submission)
    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError:
        raise HTTPException(409, "Submission already exists; retry to update it")
    if course.teacher:
        notify(db, course.teacher.user_id, "assignment_submission",
               "Assignment submitted",
               f"{user.full_name} submitted '{assignment.title}'"
               + (" (late)." if late else "."),
               f"/courses/{course.id}")
    db.commit()
    db.refresh(submission)
    return submission_out(submission, user.full_name)


@router.get("/assignments/{assignment_id}/my-submission")
def my_submission(assignment_id: str, db: Session = Depends(get_db),
                  user: User = Depends(student_only)):
    assignment = _get_assignment(db, assignment_id)
    sub = _my_submission(db, assignment.id, user.id)
    return {"assignment_id": assignment.id, "status": display_status(sub),
            "submission": submission_out(sub, user.full_name) if sub else None}


@router.get("/assignments/{assignment_id}/submissions")
def list_submissions(assignment_id: str, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    assignment = _get_assignment(db, assignment_id)
    course = get_course(db, assignment.course_service_id)
    require_owner_or_admin(course, user)
    rows = db.scalars(select(AssignmentSubmission).where(
        AssignmentSubmission.assignment_id == assignment.id)
        .order_by(AssignmentSubmission.submitted_at)).all()
    items = []
    for s in rows:
        student = db.get(User, s.student_id)
        items.append(submission_out(s, student.full_name if student else None))
    enrolled = db.scalars(select(Enrollment.student_id).where(
        Enrollment.course_service_id == course.id,
        Enrollment.status.in_((EnrollmentStatus.ACTIVE,
                               EnrollmentStatus.COMPLETED)))).all()
    summary = {"enrolled": len(enrolled), "submitted": len(rows),
               "pending": max(0, len(enrolled) - len(rows)),
               "late": sum(1 for s in rows if s.is_late),
               "evaluated": sum(1 for s in rows if s.status == "evaluated"),
               "under_review": sum(1 for s in rows if s.status == "under_review"),
               "revision_required": sum(1 for s in rows
                                        if s.status == "revision_required")}
    return {"items": items, "summary": summary}


def _get_submission(db: Session, submission_id: str,
                    user: User) -> tuple[AssignmentSubmission, Assignment, TeacherService]:
    submission = db.get(AssignmentSubmission, submission_id)
    if submission is None:
        raise HTTPException(404, "Submission not found")
    assignment = _get_assignment(db, submission.assignment_id)
    course = get_course(db, assignment.course_service_id)
    owner_or_admin = user.role == Role.ADMIN or (
        course.teacher and course.teacher.user_id == user.id)
    if submission.student_id != user.id and not owner_or_admin:
        raise HTTPException(404, "Submission not found")
    return submission, assignment, course


@router.get("/submissions/{submission_id}")
def submission_detail(submission_id: str, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    submission, _a, _c = _get_submission(db, submission_id, user)
    student = db.get(User, submission.student_id)
    return submission_out(submission, student.full_name if student else None)


@router.get("/submissions/{submission_id}/download")
def download_submission(submission_id: str, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    submission, _a, _c = _get_submission(db, submission_id, user)
    if not submission.storage_key:
        raise HTTPException(404, "This submission has no file")
    return file_download(read_private(submission.storage_key),
                         submission.original_filename, submission.content_type)


@router.post("/submissions/{submission_id}/under-review")
def mark_under_review(submission_id: str, db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    submission, _a, course = _get_submission(db, submission_id, user)
    require_owner(course, user)
    if submission.status not in ("submitted",):
        raise HTTPException(409, f"Cannot move a {submission.status} submission "
                                 "to under_review")
    submission.status = "under_review"
    db.commit()
    return submission_out(submission)


@router.post("/submissions/{submission_id}/evaluate")
def evaluate_submission(submission_id: str, payload: EvaluateIn,
                        db: Session = Depends(get_db),
                        user: User = Depends(teacher_only)):
    submission, assignment, course = _get_submission(db, submission_id, user)
    require_owner(course, user)
    if payload.marks > assignment.max_marks:
        raise HTTPException(
            400, f"marks must be between 0 and {assignment.max_marks}")
    first_evaluation = submission.status != "evaluated"
    submission.marks = payload.marks
    submission.feedback = payload.feedback
    submission.status = "evaluated"
    submission.evaluated_by = user.id
    submission.evaluated_at = now()
    db.flush()
    xp = None
    if first_evaluation:
        xp = award_lms_xp(db, submission.student_id, "assignment_evaluated",
                          f"assignment:{assignment.id}:{submission.student_id}",
                          assignment.title, "assignment", assignment.id)
    notify(db, submission.student_id, "assignment_evaluated",
           "Assignment evaluated",
           f"'{assignment.title}': {payload.marks}/{assignment.max_marks}."
           + (f" Feedback: {payload.feedback}" if payload.feedback else ""),
           f"/courses/{course.id}")
    completion = None
    enrollment = enrollment_access(db, submission.student_id, course.id)
    student = db.get(User, submission.student_id)
    if enrollment and student:
        completion = evaluate_completion(db, enrollment, course, student)
    audit(db, user, "lms.assignment_evaluate", "assignment_submission",
          submission.id, f"{payload.marks}/{assignment.max_marks}")
    db.commit()
    data = submission_out(submission)
    data["xp_award"] = xp
    data["completion"] = completion
    return data


@router.post("/submissions/{submission_id}/request-revision")
def request_revision(submission_id: str, payload: FeedbackIn,
                     db: Session = Depends(get_db),
                     user: User = Depends(teacher_only)):
    submission, assignment, course = _get_submission(db, submission_id, user)
    require_owner(course, user)
    if submission.status == "evaluated":
        raise HTTPException(409, "Evaluated submissions cannot be returned "
                                 "for revision")
    submission.status = "revision_required"
    submission.feedback = payload.feedback
    notify(db, submission.student_id, "assignment_revision",
           "Revision requested",
           f"'{assignment.title}': {payload.feedback}", f"/courses/{course.id}")
    audit(db, user, "lms.assignment_revision", "assignment_submission",
          submission.id)
    db.commit()
    return submission_out(submission)


@router.get("/my-assignments")
def my_assignments(db: Session = Depends(get_db), user: User = Depends(student_only)):
    course_ids = list(db.scalars(select(Enrollment.course_service_id).where(
        Enrollment.student_id == user.id,
        Enrollment.status.in_((EnrollmentStatus.ACTIVE,
                               EnrollmentStatus.COMPLETED)))).all())
    rows = db.scalars(select(Assignment).where(
        Assignment.course_service_id.in_(course_ids)
        if course_ids else Assignment.id.is_(None),
        Assignment.status == "published")
        .order_by(Assignment.deadline)).all()
    items = []
    for a in rows:
        course = db.get(TeacherService, a.course_service_id)
        item = assignment_out(a, _my_submission(db, a.id, user.id),
                              include_submission=True)
        item["course_title"] = course.title if course else None
        items.append(item)
    pending = [i for i in items if i["my_status"] in ("pending", "revision_required")]
    return {"items": items, "pending": pending, "total": len(items)}


# -------------------------------------------------------------------- quizzes --
def _validate_question(q: QuizQuestionIn) -> dict:
    if q.question_type == "mcq":
        if len(q.options) < 2:
            raise HTTPException(400, "MCQ questions need at least 2 options")
        if q.correct_option_index is None or q.correct_option_index >= len(q.options):
            raise HTTPException(400, "correct_option_index must point at an option")
        if len({o.strip().lower() for o in q.options}) != len(q.options):
            raise HTTPException(400, "Options must be distinct")
        return {"options": q.options, "correct": q.correct_option_index,
                "correct_text": None}
    if q.question_type == "true_false":
        if q.correct_option_index not in (0, 1):
            raise HTTPException(400, "true_false correct_option_index must be "
                                     "0 (True) or 1 (False)")
        return {"options": ["True", "False"], "correct": q.correct_option_index,
                "correct_text": None}
    if not q.correct_answer_text:
        raise HTTPException(400, "short_answer questions need correct_answer_text "
                                 "(reference answer for the grader)")
    return {"options": [], "correct": -1, "correct_text": q.correct_answer_text}


def _add_quiz_question(db: Session, quiz: Assessment, q: QuizQuestionIn,
                       order: int) -> AssessmentQuestion:
    parsed = _validate_question(q)
    question = AssessmentQuestion(
        assessment_id=quiz.id, prompt=q.prompt,
        options_json=json.dumps(parsed["options"]),
        correct_option_index=parsed["correct"], points=q.points,
        sort_order=order, question_type=q.question_type,
        correct_answer_text=parsed["correct_text"], explanation=q.explanation,
        difficulty=Difficulty.MEDIUM, topic=quiz.topic)
    db.add(question)
    return question


def quiz_out(db: Session, quiz: Assessment, user: User,
             include_questions: bool = False) -> dict:
    course = db.get(TeacherService, quiz.course_service_id) \
        if quiz.course_service_id else None
    owner_or_admin = user.role == Role.ADMIN or quiz.created_by == user.id
    data = {"id": quiz.id, "course_id": quiz.course_service_id,
            "course_title": course.title if course else None,
            "title": quiz.title, "description": quiz.description,
            "duration_minutes": quiz.duration_minutes,
            "max_attempts": quiz.max_attempts, "pass_percent": quiz.pass_percent,
            "available_from": iso(quiz.available_from),
            "available_until": iso(quiz.available_until),
            "results_visibility": quiz.results_visibility,
            "is_published": quiz.is_published, "is_demo": quiz.is_demo,
            "questions_count": len(quiz.questions),
            "total_points": sum(q.points for q in quiz.questions),
            "created_at": iso(quiz.created_at)}
    if user.role == Role.STUDENT:
        attempts = db.scalars(select(AssessmentAttempt).where(
            AssessmentAttempt.assessment_id == quiz.id,
            AssessmentAttempt.student_id == user.id)).all()
        submitted = [a for a in attempts if a.status == AttemptStatus.SUBMITTED]
        data["attempts_used"] = len(submitted)
        data["attempts_remaining"] = max(0, quiz.max_attempts - len(submitted))
        data["best_percent"] = max((a.percent or 0 for a in submitted), default=None)
        data["passed"] = any(a.passed for a in submitted)
    if include_questions:
        data["questions"] = []
        for q in quiz.questions:
            item = {"id": q.id, "prompt": q.prompt,
                    "question_type": q.question_type,
                    "options": json.loads(q.options_json), "points": q.points,
                    "order_index": q.sort_order}
            if owner_or_admin:
                item["correct_option_index"] = (
                    q.correct_option_index if q.correct_option_index >= 0 else None)
                item["correct_answer_text"] = q.correct_answer_text
                item["explanation"] = q.explanation
            data["questions"].append(item)
    return data


def _get_quiz(db: Session, quiz_id: str) -> Assessment:
    quiz = db.get(Assessment, quiz_id)
    if quiz is None or not quiz.course_service_id:
        raise HTTPException(404, "Quiz not found")
    return quiz


def _quiz_course_owner(db: Session, quiz: Assessment, user: User) -> TeacherService:
    course = get_course(db, quiz.course_service_id)
    require_owner(course, user)
    return course


@router.post("/courses/{course_id}/quizzes", status_code=201)
def create_quiz(course_id: str, payload: QuizIn, db: Session = Depends(get_db),
                user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    if payload.available_from and payload.available_until and \
            aware(payload.available_until) <= aware(payload.available_from):
        raise HTTPException(400, "available_until must be after available_from")
    if payload.publish and not payload.questions:
        raise HTTPException(400, "Add at least one question before publishing")
    quiz = Assessment(
        created_by=user.id, course_service_id=course.id, title=payload.title,
        description=payload.description,
        subject_name=(course.subject.name if course.subject else "General"),
        topic=course.title, duration_minutes=payload.duration_minutes,
        max_attempts=payload.max_attempts, pass_percent=payload.pass_percent,
        require_all_answers=False, is_published=payload.publish,
        is_practice=False, available_from=aware(payload.available_from),
        available_until=aware(payload.available_until),
        results_visibility=payload.results_visibility)
    db.add(quiz)
    db.flush()
    for i, q in enumerate(payload.questions):
        _add_quiz_question(db, quiz, q, i)
    if payload.publish:
        notify_enrolled(db, course, "quiz", "New quiz",
                        f"'{payload.title}' is now available.",
                        f"/courses/{course.id}")
    audit(db, user, "lms.quiz_create", "quiz", quiz.id)
    db.commit()
    db.refresh(quiz)
    return quiz_out(db, quiz, user, include_questions=True)


@router.get("/courses/{course_id}/quizzes")
def list_quizzes(course_id: str, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    if not can_access_content(db, course, user):
        raise HTTPException(403, "Enroll in this course to see its quizzes")
    rows = db.scalars(select(Assessment).where(
        Assessment.course_service_id == course.id,
        Assessment.is_practice.is_(False))
        .order_by(Assessment.created_at.desc())).all()
    owner_or_admin = user.role == Role.ADMIN or (
        course.teacher and course.teacher.user_id == user.id)
    items = [quiz_out(db, q, user) for q in rows
             if owner_or_admin or q.is_published]
    return {"items": items, "total": len(items)}


@router.get("/quizzes/{quiz_id}")
def quiz_detail(quiz_id: str, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    quiz = _get_quiz(db, quiz_id)
    course = get_course(db, quiz.course_service_id)
    owner_or_admin = user.role == Role.ADMIN or quiz.created_by == user.id
    if not owner_or_admin:
        if not quiz.is_published:
            raise HTTPException(404, "Quiz not found")
        if not can_access_content(db, course, user):
            raise HTTPException(403, "Enroll in this course to see this quiz")
    # Students never receive questions here (timer starts with the attempt)
    # and never receive correct answers in any student payload.
    return quiz_out(db, quiz, user, include_questions=owner_or_admin)


@router.patch("/quizzes/{quiz_id}")
def update_quiz(quiz_id: str, payload: QuizUpdateIn, db: Session = Depends(get_db),
                user: User = Depends(teacher_only)):
    quiz = _get_quiz(db, quiz_id)
    _quiz_course_owner(db, quiz, user)
    data = payload.model_dump(exclude_unset=True)
    for key in ("available_from", "available_until"):
        if data.get(key) is not None:
            data[key] = aware(data[key])
    for key, value in data.items():
        if value is not None:
            setattr(quiz, key, value)
    if quiz.available_from and quiz.available_until and \
            aware(quiz.available_until) <= aware(quiz.available_from):
        raise HTTPException(400, "available_until must be after available_from")
    db.commit()
    return quiz_out(db, quiz, user, include_questions=True)


@router.post("/quizzes/{quiz_id}/questions", status_code=201)
def add_quiz_question(quiz_id: str, payload: QuizQuestionIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(teacher_only)):
    quiz = _get_quiz(db, quiz_id)
    _quiz_course_owner(db, quiz, user)
    if db.scalar(select(AssessmentAttempt.id).where(
            AssessmentAttempt.assessment_id == quiz.id)):
        raise HTTPException(409, "Questions cannot change after attempts exist")
    question = _add_quiz_question(db, quiz, payload, len(quiz.questions))
    db.commit()
    db.refresh(question)
    return {"id": question.id, "questions_count": len(quiz.questions) + 1}


@router.delete("/quizzes/{quiz_id}/questions/{question_id}")
def delete_quiz_question(quiz_id: str, question_id: str,
                         db: Session = Depends(get_db),
                         user: User = Depends(teacher_only)):
    quiz = _get_quiz(db, quiz_id)
    _quiz_course_owner(db, quiz, user)
    if db.scalar(select(AssessmentAttempt.id).where(
            AssessmentAttempt.assessment_id == quiz.id)):
        raise HTTPException(409, "Questions cannot change after attempts exist")
    question = db.get(AssessmentQuestion, question_id)
    if question is None or question.assessment_id != quiz.id:
        raise HTTPException(404, "Question not found")
    db.delete(question)
    db.commit()
    return {"detail": "Question deleted"}


@router.post("/quizzes/{quiz_id}/publish")
def publish_quiz(quiz_id: str, db: Session = Depends(get_db),
                 user: User = Depends(teacher_only)):
    quiz = _get_quiz(db, quiz_id)
    course = _quiz_course_owner(db, quiz, user)
    if not quiz.questions:
        raise HTTPException(400, "Add at least one question before publishing")
    if quiz.is_published:
        raise HTTPException(409, "Quiz is already published")
    quiz.is_published = True
    notify_enrolled(db, course, "quiz", "New quiz",
                    f"'{quiz.title}' is now available.", f"/courses/{course.id}")
    audit(db, user, "lms.quiz_publish", "quiz", quiz.id)
    db.commit()
    return quiz_out(db, quiz, user)


@router.post("/quizzes/{quiz_id}/unpublish")
def unpublish_quiz(quiz_id: str, db: Session = Depends(get_db),
                   user: User = Depends(teacher_only)):
    quiz = _get_quiz(db, quiz_id)
    _quiz_course_owner(db, quiz, user)
    quiz.is_published = False
    db.commit()
    return quiz_out(db, quiz, user)


def attempt_out(db: Session, attempt: AssessmentAttempt, user: User) -> dict:
    quiz = db.get(Assessment, attempt.assessment_id)
    owner_or_admin = user.role == Role.ADMIN or (
        quiz and quiz.created_by == user.id)
    data = {"id": attempt.id, "quiz_id": attempt.assessment_id,
            "quiz_title": quiz.title if quiz else None,
            "course_id": quiz.course_service_id if quiz else None,
            "student_id": attempt.student_id, "status": attempt.status.value,
            "grading_status": attempt.grading_status,
            "started_at": iso(attempt.started_at),
            "submitted_at": iso(attempt.submitted_at),
            "deadline": (iso(aware(attempt.started_at)
                             + timedelta(minutes=quiz.duration_minutes))
                         if quiz else None)}
    show_results = owner_or_admin or (
        quiz and quiz.results_visibility == "immediate"
        and attempt.grading_status != "pending_manual") or (
        quiz and quiz.results_visibility == "after_grading"
        and attempt.grading_status in ("auto_graded", "graded"))
    data["results_visible"] = bool(show_results)
    if show_results and attempt.status == AttemptStatus.SUBMITTED:
        data.update({"score_points": attempt.score_points,
                     "max_points": attempt.max_points,
                     "percent": attempt.percent, "passed": attempt.passed})
        responses = db.scalars(select(AssessmentResponse).where(
            AssessmentResponse.attempt_id == attempt.id)).all()
        questions = {q.id: q for q in quiz.questions} if quiz else {}
        data["answers"] = []
        for r in responses:
            q = questions.get(r.question_id)
            item = {"question_id": r.question_id,
                    "selected_option_index": r.selected_option_index,
                    "text_answer": r.text_answer,
                    "is_correct": r.is_correct,
                    "awarded_points": r.awarded_points,
                    "grader_feedback": r.grader_feedback}
            if q and q.question_type != "short_answer":
                item["correct_option_index"] = q.correct_option_index
            if q:
                item["explanation"] = q.explanation
            data["answers"].append(item)
    else:
        data.update({"score_points": None, "max_points": attempt.max_points,
                     "percent": None, "passed": None, "answers": []})
    return data


@router.post("/quizzes/{quiz_id}/attempts", status_code=201)
def start_quiz_attempt(quiz_id: str, db: Session = Depends(get_db),
                       user: User = Depends(student_only)):
    quiz = _get_quiz(db, quiz_id)
    course = get_course(db, quiz.course_service_id)
    if not quiz.is_published:
        raise HTTPException(404, "Quiz not found")
    if enrollment_access(db, user.id, course.id) is None:
        raise HTTPException(403, "Enroll in this course to attempt this quiz")
    current = now()
    if quiz.available_from and current < aware(quiz.available_from):
        raise HTTPException(403, f"Quiz opens at {iso(quiz.available_from)}")
    if quiz.available_until and current > aware(quiz.available_until):
        raise HTTPException(403, "Quiz is closed")
    existing = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == quiz.id,
        AssessmentAttempt.student_id == user.id)).all()
    for stale in [a for a in existing if a.status == AttemptStatus.IN_PROGRESS]:
        if current > aware(stale.started_at) + timedelta(
                minutes=quiz.duration_minutes, seconds=60):
            stale.status = AttemptStatus.EXPIRED
    db.flush()
    in_progress = [a for a in existing if a.status == AttemptStatus.IN_PROGRESS]
    if in_progress:
        raise HTTPException(409, f"Attempt already in progress: {in_progress[0].id}")
    submitted = [a for a in existing if a.status == AttemptStatus.SUBMITTED]
    if len(submitted) >= quiz.max_attempts:
        raise HTTPException(409, "Maximum attempts reached for this quiz")
    attempt = AssessmentAttempt(assessment_id=quiz.id, student_id=user.id)
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    data = attempt_out(db, attempt, user)
    # Questions WITHOUT any correct-answer fields.
    data["questions"] = [
        {"id": q.id, "prompt": q.prompt, "question_type": q.question_type,
         "options": json.loads(q.options_json), "points": q.points,
         "order_index": q.sort_order} for q in quiz.questions]
    return data


def _finalize_attempt(db: Session, quiz: Assessment, attempt: AssessmentAttempt,
                      course: TeacherService) -> dict | None:
    """Recompute score from responses; XP once per quiz on first pass."""
    responses = db.scalars(select(AssessmentResponse).where(
        AssessmentResponse.attempt_id == attempt.id)).all()
    max_points = sum(q.points for q in quiz.questions)
    score = sum(r.awarded_points or 0 for r in responses)
    attempt.score_points = int(round(score))
    attempt.max_points = max_points
    attempt.percent = round(100 * score / max_points, 1) if max_points else 0
    attempt.passed = attempt.percent >= quiz.pass_percent
    db.flush()
    xp = None
    if attempt.passed:
        xp = award_lms_xp(db, attempt.student_id, "quiz_pass",
                          f"quiz-pass:{quiz.id}:{attempt.student_id}",
                          quiz.title, "quiz", quiz.id)
        enrollment = enrollment_access(db, attempt.student_id, course.id)
        student = db.get(User, attempt.student_id)
        if enrollment and student:
            evaluate_completion(db, enrollment, course, student)
    return xp


@router.post("/quiz-attempts/{attempt_id}/submit",
             dependencies=[Depends(rate_limit("lms-quiz-submit", limit=60))])
def submit_quiz_attempt(attempt_id: str, payload: QuizSubmitIn,
                        db: Session = Depends(get_db),
                        user: User = Depends(student_only)):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if attempt is None or attempt.student_id != user.id:
        raise HTTPException(404, "Attempt not found")
    if attempt.status != AttemptStatus.IN_PROGRESS:
        raise HTTPException(409, "This attempt has already been submitted")
    quiz = _get_quiz(db, attempt.assessment_id)
    course = get_course(db, quiz.course_service_id)
    deadline = aware(attempt.started_at) + timedelta(
        minutes=quiz.duration_minutes, seconds=60)
    if now() > deadline:
        attempt.status = AttemptStatus.EXPIRED
        db.commit()
        raise HTTPException(409, "Submission time has expired for this attempt")
    questions = {q.id: q for q in quiz.questions}
    seen: set[str] = set()
    for answer in payload.answers:
        if answer.question_id in seen:
            raise HTTPException(400, "Duplicate answer for the same question")
        seen.add(answer.question_id)
        question = questions.get(answer.question_id)
        if question is None:
            raise HTTPException(400, "Answer references a question outside this quiz")
        if question.question_type in ("mcq", "true_false"):
            if answer.selected_option_index is None or \
                    answer.selected_option_index >= len(json.loads(question.options_json)):
                raise HTTPException(400, "Selected option does not exist for a question")
    has_short = any(q.question_type == "short_answer" for q in quiz.questions)
    for qid, question in questions.items():
        answer = next((a for a in payload.answers if a.question_id == qid), None)
        if question.question_type == "short_answer":
            db.add(AssessmentResponse(
                attempt_id=attempt.id, question_id=qid, student_id=user.id,
                selected_option_index=None, is_correct=None,
                text_answer=answer.text_answer if answer else None,
                awarded_points=None, topic=question.topic,
                difficulty=question.difficulty.value))
        else:
            correct = bool(answer) and \
                answer.selected_option_index == question.correct_option_index
            db.add(AssessmentResponse(
                attempt_id=attempt.id, question_id=qid, student_id=user.id,
                selected_option_index=answer.selected_option_index if answer else None,
                is_correct=correct,
                awarded_points=float(question.points) if correct else 0.0,
                topic=question.topic, difficulty=question.difficulty.value))
    attempt.status = AttemptStatus.SUBMITTED
    attempt.submitted_at = now()
    attempt.grading_status = "pending_manual" if has_short else "auto_graded"
    db.flush()
    xp = None
    if not has_short:
        xp = _finalize_attempt(db, quiz, attempt, course)
    else:
        # Partial objective score is stored but passed stays undecided
        # until manual grading finishes.
        responses = db.scalars(select(AssessmentResponse).where(
            AssessmentResponse.attempt_id == attempt.id)).all()
        attempt.max_points = sum(q.points for q in quiz.questions)
        attempt.score_points = int(round(
            sum(r.awarded_points or 0 for r in responses)))
        attempt.percent = None
        attempt.passed = None
        if course.teacher:
            notify(db, course.teacher.user_id, "quiz_grading",
                   "Quiz needs manual grading",
                   f"{user.full_name} submitted '{quiz.title}' with "
                   "short-answer questions.", f"/courses/{course.id}")
    log_activity(db, user.id, "quiz_submitted", "quiz", quiz.id)
    db.commit()
    data = attempt_out(db, attempt, user)
    data["xp_award"] = xp
    return data


@router.get("/quiz-attempts/{attempt_id}")
def quiz_attempt_detail(attempt_id: str, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(404, "Attempt not found")
    quiz = _get_quiz(db, attempt.assessment_id)
    if attempt.student_id != user.id and quiz.created_by != user.id \
            and user.role != Role.ADMIN:
        raise HTTPException(404, "Attempt not found")
    return attempt_out(db, attempt, user)


@router.get("/quizzes/{quiz_id}/attempts")
def list_quiz_attempts(quiz_id: str, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    quiz = _get_quiz(db, quiz_id)
    course = get_course(db, quiz.course_service_id)
    require_owner_or_admin(course, user)
    rows = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == quiz.id)
        .order_by(AssessmentAttempt.started_at.desc())).all()
    items = []
    for a in rows:
        item = attempt_out(db, a, user)
        student = db.get(User, a.student_id)
        item["student_name"] = student.full_name if student else None
        items.append(item)
    submitted = [a for a in rows if a.status == AttemptStatus.SUBMITTED]
    percents = [a.percent for a in submitted if a.percent is not None]
    return {"items": items, "summary": {
        "attempts": len(submitted),
        "average_percent": round(sum(percents) / len(percents), 1) if percents else None,
        "passed": sum(1 for a in submitted if a.passed),
        "pending_manual": sum(1 for a in submitted
                              if a.grading_status == "pending_manual")}}


@router.get("/quizzes/{quiz_id}/grading-queue")
def grading_queue(quiz_id: str, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    quiz = _get_quiz(db, quiz_id)
    course = get_course(db, quiz.course_service_id)
    require_owner_or_admin(course, user)
    attempts = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.assessment_id == quiz.id,
        AssessmentAttempt.grading_status == "pending_manual")).all()
    questions = {q.id: q for q in quiz.questions}
    items = []
    for attempt in attempts:
        student = db.get(User, attempt.student_id)
        answers = []
        for r in db.scalars(select(AssessmentResponse).where(
                AssessmentResponse.attempt_id == attempt.id)).all():
            q = questions.get(r.question_id)
            if q and q.question_type == "short_answer":
                answers.append({
                    "question_id": q.id, "prompt": q.prompt,
                    "points": q.points, "text_answer": r.text_answer,
                    "reference_answer": q.correct_answer_text,
                    "awarded_points": r.awarded_points})
        items.append({"attempt_id": attempt.id, "student_id": attempt.student_id,
                      "student_name": student.full_name if student else None,
                      "submitted_at": iso(attempt.submitted_at),
                      "answers": answers})
    return {"items": items, "total": len(items)}


@router.post("/quiz-attempts/{attempt_id}/grade")
def grade_quiz_attempt(attempt_id: str, payload: QuizGradeIn,
                       db: Session = Depends(get_db),
                       user: User = Depends(teacher_only)):
    attempt = db.get(AssessmentAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(404, "Attempt not found")
    quiz = _get_quiz(db, attempt.assessment_id)
    course = _quiz_course_owner(db, quiz, user)
    if attempt.grading_status != "pending_manual":
        raise HTTPException(409, "This attempt is not awaiting manual grading")
    questions = {q.id: q for q in quiz.questions}
    responses = {r.question_id: r for r in db.scalars(select(AssessmentResponse).where(
        AssessmentResponse.attempt_id == attempt.id)).all()}
    for grade in payload.grades:
        question = questions.get(grade.question_id)
        response = responses.get(grade.question_id)
        if question is None or response is None \
                or question.question_type != "short_answer":
            raise HTTPException(400, "Grades must reference short-answer "
                                     "questions of this attempt")
        if grade.awarded_points > question.points:
            raise HTTPException(
                400, f"awarded_points cannot exceed {question.points} for a question")
        response.awarded_points = grade.awarded_points
        response.is_correct = grade.awarded_points >= question.points
        response.grader_feedback = grade.feedback
    db.flush()
    ungraded = [r for r in responses.values()
                if questions[r.question_id].question_type == "short_answer"
                and r.awarded_points is None]
    xp = None
    if not ungraded:
        attempt.grading_status = "graded"
        attempt.graded_by = user.id
        attempt.graded_at = now()
        xp = _finalize_attempt(db, quiz, attempt, course)
        notify(db, attempt.student_id, "quiz_result", "Quiz graded",
               f"'{quiz.title}': {attempt.percent}% "
               f"({'passed' if attempt.passed else 'not passed'}).",
               f"/courses/{course.id}")
    audit(db, user, "lms.quiz_grade", "quiz_attempt", attempt.id)
    db.commit()
    data = attempt_out(db, attempt, user)
    data["xp_award"] = xp
    return data


@router.get("/my-quiz-results")
def my_quiz_results(db: Session = Depends(get_db), user: User = Depends(student_only)):
    rows = db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == user.id,
        AssessmentAttempt.status == AttemptStatus.SUBMITTED)
        .order_by(AssessmentAttempt.submitted_at.desc())).all()
    items = []
    for a in rows:
        quiz = db.get(Assessment, a.assessment_id)
        if quiz is None or not quiz.course_service_id:
            continue
        items.append(attempt_out(db, a, user))
    return {"items": items, "total": len(items)}
