"""Allowlisted assistant tools — read/draft only.

Hard rules enforced here, not by prompts:
* A tool runs only for its declared roles and only on the caller's own
  data (student tools take no student_id argument at all, so there is no
  IDOR surface; teacher availability/search expose public marketplace data).
* No tool writes grades, XP, bookings, enrollments, payments or roles.
  GenerateLearningPlan returns a draft; nothing is persisted.
* Inputs are length/count limited; each call has a time budget check.
* ExplainAssessmentConcept never reveals answer keys — for topics the
  student has not attempted it gives concept guidance only.
"""
import json
import time
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.phase2 import current_streak, level_for_xp, total_xp
from app.db.models import (AccountStatus, Availability, ListingStatus, Role,
                           ServiceKind, TeacherProfile, TeacherService, User,
                           VerificationStatus)
from app.db.models_phase2 import (Assessment, AssessmentAttempt,
                                  AssessmentResponse, AttemptStatus,
                                  CourseModule, Enrollment, EnrollmentStatus,
                                  GoalStatus, KnowledgeGap, LearningGoal, Lesson,
                                  LessonProgress, ResearchDocument,
                                  ResearchProject, ResearchProjectMember,
                                  StudentBadge)
from app.modules.ai.rag.pipeline import search_documents
from app.modules.ai.recommendations.engine import recommend_courses, recommend_teachers

MAX_ARG_CHARS = 500


class ToolError(Exception):
    pass


@dataclass
class ToolContext:
    db: Session
    user: User
    language: str = "en"
    deadline: float = field(default_factory=lambda: time.monotonic() + 10)


@dataclass
class ToolSpec:
    name: str
    description: str
    roles: tuple
    handler: object


def _clean(value, limit=MAX_ARG_CHARS):
    return str(value)[:limit].strip() if value is not None else ""


def _limit(args, default=5, maximum=10):
    try:
        return max(1, min(int(args.get("limit", default)), maximum))
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------- handlers ---
def _profile(ctx, args):
    user = ctx.user
    if user.role == Role.TEACHER and user.teacher_profile:
        t = user.teacher_profile
        return {"role": "TEACHER", "name": user.full_name, "headline": t.headline,
                "subjects": [ts.subject.name for ts in t.subjects],
                "levels": [tl.level.code for tl in t.levels],
                "experience_years": t.experience_years,
                "rating": round(t.rating_avg, 2), "rating_count": t.rating_count,
                "verification_status": t.verification_status.value}
    p = user.student_profile
    return {"role": user.role.value, "name": user.full_name,
            "academic_level": p.academic_level if p else None,
            "institution": p.institution if p else None,
            "goals_text": p.goals if p else None,
            "interests": json.loads(p.subjects_interests) if p and p.subjects_interests else [],
            "preferred_language": p.preferred_language if p else None,
            "budget_max_pkr": p.budget_max_pkr if p else None}


def _goals(ctx, args):
    goals = ctx.db.scalars(select(LearningGoal).where(
        LearningGoal.student_id == ctx.user.id)
        .order_by(LearningGoal.created_at.desc()).limit(20)).all()
    return {"goals": [{"title": g.title, "subject": g.subject_name,
                       "status": g.status.value, "progress_percent": g.progress_percent,
                       "target_date": g.target_date.isoformat() if g.target_date else None}
                      for g in goals]}


def _assessment_summary(ctx, args):
    attempts = ctx.db.scalars(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == ctx.user.id,
        AssessmentAttempt.status == AttemptStatus.SUBMITTED)
        .order_by(AssessmentAttempt.submitted_at.desc()).limit(20)).all()
    percents = [a.percent for a in attempts if a.percent is not None]
    gaps = ctx.db.scalars(select(KnowledgeGap).where(
        KnowledgeGap.student_id == ctx.user.id,
        KnowledgeGap.status == "OPEN")
        .order_by(KnowledgeGap.accuracy_percent).limit(5)).all()
    items = []
    for a in attempts[:10]:
        assessment = ctx.db.get(Assessment, a.assessment_id)
        items.append({"title": assessment.title if assessment else None,
                      "subject": assessment.subject_name if assessment else None,
                      "percent": a.percent, "passed": a.passed,
                      "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None})
    return {"attempts": len(attempts),
            "average_percent": round(sum(percents) / len(percents), 1) if percents else None,
            "passed": sum(1 for a in attempts if a.passed), "recent": items,
            "knowledge_gaps": [{"subject": g.subject_name, "topic": g.topic,
                                "accuracy_percent": g.accuracy_percent,
                                "responses": g.responses_count} for g in gaps]}


def _course_progress(ctx, args):
    enrollments = ctx.db.scalars(select(Enrollment).where(
        Enrollment.student_id == ctx.user.id).limit(20)).all()
    out = []
    for enr in enrollments:
        course = ctx.db.get(TeacherService, enr.course_service_id)
        lessons = ctx.db.scalars(select(Lesson).join(
            CourseModule, Lesson.module_id == CourseModule.id).where(
            CourseModule.course_service_id == enr.course_service_id)
            .order_by(CourseModule.sort_order, Lesson.sort_order)).all()
        done = set(ctx.db.scalars(select(LessonProgress.lesson_id).where(
            LessonProgress.student_id == ctx.user.id,
            LessonProgress.completed.is_(True))).all()) if lessons else set()
        completed = sum(1 for lesson in lessons if lesson.id in done)
        nxt = next((lesson.title for lesson in lessons if lesson.id not in done), None)
        out.append({"course_id": enr.course_service_id,
                    "title": course.title if course else None,
                    "status": enr.status.value, "total_lessons": len(lessons),
                    "completed_lessons": completed,
                    "percent": round(100 * completed / len(lessons), 1) if lessons else 0,
                    "next_lesson": nxt})
    return {"courses": out}


def _search_teachers(ctx, args):
    query = _clean(args.get("query")).lower()
    subject = _clean(args.get("subject")) or None
    if ctx.user.role == Role.STUDENT and not query:
        items = recommend_teachers(ctx.db, ctx.user, limit=_limit(args),
                                   subject=subject, record=False)
        return {"teachers": items, "method": "baseline_hybrid"}
    teachers = ctx.db.scalars(select(TeacherProfile).where(
        TeacherProfile.verification_status == VerificationStatus.VERIFIED)).all()
    out = []
    for t in teachers:
        if t.user.status != AccountStatus.ACTIVE:
            continue
        subjects = [ts.subject.name for ts in t.subjects]
        haystack = " ".join([t.user.full_name, t.headline or "", *subjects]).lower()
        if query and query not in haystack:
            continue
        if subject and subject.lower() not in [s.lower() for s in subjects]:
            continue
        prices = [s.price_pkr for s in t.services if s.status == ListingStatus.APPROVED]
        out.append({"teacher_id": t.id, "name": t.user.full_name,
                    "headline": t.headline, "subjects": subjects,
                    "levels": [tl.level.code for tl in t.levels],
                    "rating": round(t.rating_avg, 2), "rating_count": t.rating_count,
                    "price_from_pkr": min(prices) if prices else None,
                    "is_verified": True, "trial_available": t.trial_available,
                    "reasons": ["Verified teacher matching your search"]})
    out.sort(key=lambda x: -x["rating"])
    return {"teachers": out[:_limit(args)], "method": "marketplace_search"}


def _search_courses(ctx, args):
    query = _clean(args.get("query")).lower()
    if ctx.user.role == Role.STUDENT and not query:
        return {"courses": recommend_courses(ctx.db, ctx.user, limit=_limit(args),
                                             record=False),
                "method": "baseline_hybrid"}
    courses = ctx.db.scalars(select(TeacherService).where(
        TeacherService.kind == ServiceKind.COURSE,
        TeacherService.status == ListingStatus.APPROVED)).all()
    out = []
    for c in courses:
        if (c.teacher is None
                or c.teacher.verification_status != VerificationStatus.VERIFIED
                or c.teacher.user.status != AccountStatus.ACTIVE):
            continue
        subject = c.subject.name if c.subject else None
        haystack = " ".join([c.title, c.description or "", subject or ""]).lower()
        if query and query not in haystack:
            continue
        out.append({"course_id": c.id, "title": c.title, "subject": subject,
                    "level": c.level_code, "price_pkr": c.price_pkr,
                    "teacher_name": c.teacher.user.full_name,
                    "reasons": ["Approved course matching your search"]})
    return {"courses": out[:_limit(args)], "method": "marketplace_search"}


def _teacher_availability(ctx, args):
    teacher_id = _clean(args.get("teacher_id"), 64)
    if not teacher_id:
        found = _search_teachers(ctx, {"limit": 1})["teachers"]
        if not found:
            return {"availability": [], "note": "No verified teacher found."}
        teacher_id = found[0]["teacher_id"]
    teacher = ctx.db.get(TeacherProfile, teacher_id)
    if (teacher is None or teacher.verification_status != VerificationStatus.VERIFIED
            or teacher.user.status != AccountStatus.ACTIVE):
        raise ToolError("teacher not found or not verified")
    slots = ctx.db.scalars(select(Availability).where(
        Availability.teacher_id == teacher.id)
        .order_by(Availability.weekday, Availability.start_time)).all()
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return {"teacher_id": teacher.id, "name": teacher.user.full_name,
            "availability": [{"weekday": days[s.weekday] if 0 <= s.weekday < 7 else s.weekday,
                              "start": s.start_time.strftime("%H:%M"),
                              "end": s.end_time.strftime("%H:%M"),
                              "timezone": s.timezone} for s in slots],
            "note": "Weekly availability windows; booking is done by you in the marketplace."}


def _learning_resources(ctx, args):
    query = _clean(args.get("query")).lower()
    courses = _search_courses(ctx, {"query": query, "limit": _limit(args)})["courses"]
    docs = search_documents(ctx.db, ctx.user, query or "study skills",
                            top_k=3)["results"] if query else []
    return {"courses": courses, "documents": docs}


def _research_documents(ctx, args):
    query = _clean(args.get("query")) or "research"
    rag = search_documents(ctx.db, ctx.user, query, top_k=_limit(args))
    # Research-project documents the caller may access (owner/member only);
    # metadata only — file contents stay behind the research download route.
    project_ids = set(ctx.db.scalars(select(ResearchProject.id).where(
        ResearchProject.owner_id == ctx.user.id)).all())
    project_ids |= set(ctx.db.scalars(select(ResearchProjectMember.project_id).where(
        ResearchProjectMember.user_id == ctx.user.id)).all())
    research = []
    if project_ids:
        docs = ctx.db.scalars(select(ResearchDocument).where(
            ResearchDocument.project_id.in_(list(project_ids))).limit(10)).all()
        research = [{"document_id": d.id, "title": d.title,
                     "filename": d.original_filename, "project_id": d.project_id}
                    for d in docs]
    return {"citations": rag["results"], "research_documents": research,
            "mode": rag["mode"]}


def _learning_plan(ctx, args):
    goals = _goals(ctx, {})["goals"]
    summary = _assessment_summary(ctx, {})
    progress = _course_progress(ctx, {})["courses"]
    steps = []
    for gap in summary["knowledge_gaps"][:3]:
        steps.append({"kind": "practice", "title": f"Strengthen {gap['topic']}",
                      "detail": f"Accuracy {gap['accuracy_percent']}% in {gap['subject']}; "
                                f"do short daily practice and review mistakes.",
                      "href": "/assessments"})
    for course in progress:
        if course["status"] == EnrollmentStatus.ACTIVE.value and course["next_lesson"]:
            steps.append({"kind": "continue_course",
                          "title": f"Continue {course['title']}",
                          "detail": f"Next lesson: {course['next_lesson']} "
                                    f"({course['percent']}% complete).",
                          "href": f"/courses/{course['course_id']}"})
    for goal in goals:
        if goal["status"] == GoalStatus.ACTIVE.value:
            steps.append({"kind": "goal", "title": goal["title"],
                          "detail": f"Currently {goal['progress_percent']}% — schedule "
                                    f"focused sessions this week.", "href": "/dashboard/student"})
    if not steps:
        steps.append({"kind": "explore", "title": "Set a goal and take an assessment",
                      "detail": "A goal plus one assessment lets the plan personalise.",
                      "href": "/marketplace"})
    return {"draft_plan": steps[:7], "is_draft": True,
            "note": "Draft only — nothing was saved, booked or enrolled."}


def _explain_concept(ctx, args):
    topic = _clean(args.get("topic") or args.get("query")) or "this topic"
    responses = ctx.db.scalars(select(AssessmentResponse).where(
        AssessmentResponse.student_id == ctx.user.id,
        AssessmentResponse.topic.ilike(f"%{topic}%"))).all()
    attempted = len(responses)
    accuracy = (round(100 * sum(1 for r in responses if r.is_correct) / attempted, 1)
                if attempted else None)
    return {
        "topic": topic, "your_attempts_on_topic": attempted,
        "your_accuracy_percent": accuracy,
        "guidance": (
            f"To master {topic}: (1) restate the definition in your own words, "
            f"(2) work one simple example slowly, naming each step, "
            f"(3) try a slightly harder example without looking at the solution, "
            f"(4) note exactly where you got stuck and review that sub-skill. "
            + (f"You have answered {attempted} question(s) on this topic at "
               f"{accuracy}% accuracy, so focus practice there."
               if attempted else
               "You have not attempted this topic yet, so start with the "
               "introductory lesson/example before testing yourself.")),
        "note": "Concept guidance only; assessment answer keys are never shown here.",
    }


def _achievements(ctx, args):
    xp = total_xp(ctx.db, ctx.user.id)
    badges = ctx.db.scalars(select(StudentBadge).where(
        StudentBadge.student_id == ctx.user.id)).all()
    return {"total_xp": xp, "level": level_for_xp(xp),
            "current_streak_days": current_streak(ctx.db, ctx.user.id),
            "badges": [{"code": sb.badge.code, "name": sb.badge.name}
                       for sb in badges if sb.badge]}


_STUDENT = (Role.STUDENT,)
_BOTH = (Role.STUDENT, Role.TEACHER)
TOOLS: dict[str, ToolSpec] = {spec.name: spec for spec in [
    ToolSpec("GetStudentLearningProfile", "Own learning/teaching profile", _BOTH, _profile),
    ToolSpec("GetStudentLearningGoals", "Own learning goals", _STUDENT, _goals),
    ToolSpec("GetAssessmentSummary", "Own assessment summary + gaps", _STUDENT, _assessment_summary),
    ToolSpec("GetCourseProgress", "Own course progress", _STUDENT, _course_progress),
    ToolSpec("SearchTeachers", "Search verified teachers", _BOTH, _search_teachers),
    ToolSpec("SearchCourses", "Search approved courses", _BOTH, _search_courses),
    ToolSpec("GetTeacherAvailability", "Verified teacher weekly availability", _BOTH, _teacher_availability),
    ToolSpec("GetLearningResources", "Courses + documents for a topic", _BOTH, _learning_resources),
    ToolSpec("RetrieveResearchDocuments", "Own/shared RAG docs + permitted research docs", _BOTH, _research_documents),
    ToolSpec("GenerateLearningPlan", "Draft plan from goals/gaps (no writes)", _STUDENT, _learning_plan),
    ToolSpec("ExplainAssessmentConcept", "Concept guidance, no answer keys", _STUDENT, _explain_concept),
    ToolSpec("GetStudentAchievements", "Own XP/level/streak/badges", _STUDENT, _achievements),
]}


def run_tool(ctx: ToolContext, name: str, args: dict | None = None) -> dict:
    spec = TOOLS.get(name)
    if spec is None:
        raise ToolError(f"tool '{name}' is not allowlisted")
    if ctx.user.role not in spec.roles:
        raise ToolError(f"tool '{name}' is not available for role {ctx.user.role.value}")
    if time.monotonic() > ctx.deadline:
        raise ToolError("tool time budget exceeded")
    safe_args = {str(k)[:40]: (_clean(v) if isinstance(v, str) else v)
                 for k, v in (args or {}).items()
                 if k not in ("student_id", "user_id")}  # own-data only, by construction
    result = spec.handler(ctx, safe_args)
    if time.monotonic() > ctx.deadline:
        raise ToolError("tool time budget exceeded")
    return result
