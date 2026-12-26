"""Research mentorship: mentor discovery, requests, sessions, goals,
projects and permissioned document sharing. No autonomous-research claims —
this module connects students with human mentors and tracks their work."""
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import get_current_user, optional_user, require_roles
from app.core.phase2 import award_xp, log_activity, _grant_badge, ensure_gamification_catalog
from app.core.storage import DOCUMENT_TYPES, get_storage, validate_upload
from app.db.models import Role, TeacherProfile, User, VerificationStatus
from app.db.models_phase2 import (GoalStatus, MentorshipRequest,
                                  MentorshipSession, RequestStatus,
                                  ResearchDocument, ResearchGoal,
                                  ResearchProject, ResearchProjectMember)
from app.db.session import get_db
from app.schemas_phase2 import (MentorProfileIn, MentorshipRequestIn,
                                MentorshipSessionIn, ProjectMemberIn,
                                ResearchGoalIn, ResearchGoalUpdateIn,
                                ResearchProjectIn)
from app.serializers import teacher_card

router = APIRouter(prefix="/research", tags=["research"])
student_only = require_roles(Role.STUDENT)
teacher_only = require_roles(Role.TEACHER)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def mentor_out(t: TeacherProfile) -> dict:
    data = teacher_card(t)
    data["research_domains"] = json.loads(t.research_domains or "[]")
    data["is_research_mentor"] = t.is_research_mentor
    return data


@router.get("/mentors")
def list_mentors(q: str | None = None, domain: str | None = None,
                 db: Session = Depends(get_db)):
    rows = db.scalars(select(TeacherProfile).where(
        TeacherProfile.is_research_mentor.is_(True),
        TeacherProfile.verification_status == VerificationStatus.VERIFIED)).all()
    out = []
    for t in rows:
        if t.user.status.value != "ACTIVE":
            continue
        domains = json.loads(t.research_domains or "[]")
        if domain and not any(domain.lower() in d.lower() for d in domains):
            continue
        if q and q.lower() not in (t.user.full_name + " " + (t.headline or "")
                                   + " " + " ".join(domains)).lower():
            continue
        out.append(mentor_out(t))
    return {"items": out, "total": len(out)}


@router.put("/mentors/me")
def update_mentor_profile(payload: MentorProfileIn, db: Session = Depends(get_db),
                          user: User = Depends(teacher_only)):
    profile = user.teacher_profile
    if profile is None:
        raise HTTPException(404, "Teacher profile not found")
    if payload.is_research_mentor and profile.verification_status != VerificationStatus.VERIFIED:
        raise HTTPException(403, "Only verified teachers can list research mentorship")
    profile.is_research_mentor = payload.is_research_mentor
    profile.research_domains = json.dumps(payload.research_domains)
    db.commit()
    return mentor_out(profile)


def mentorship_out(db: Session, m: MentorshipRequest) -> dict:
    mentor = db.get(TeacherProfile, m.mentor_teacher_id)
    student = db.get(User, m.student_id)
    return {"id": m.id, "student_id": m.student_id,
            "student_name": student.full_name if student else None,
            "mentor_teacher_id": m.mentor_teacher_id,
            "mentor_name": mentor.user.full_name if mentor else None,
            "research_domain": m.research_domain, "message": m.message,
            "status": m.status.value, "created_at": m.created_at.isoformat()}


@router.post("/mentorships", status_code=201)
def request_mentorship(payload: MentorshipRequestIn, db: Session = Depends(get_db),
                       user: User = Depends(student_only)):
    mentor = db.get(TeacherProfile, payload.mentor_teacher_id)
    if mentor is None or not mentor.is_research_mentor \
            or mentor.verification_status != VerificationStatus.VERIFIED \
            or mentor.user.status.value != "ACTIVE":
        raise HTTPException(404, "Research mentor not available")
    duplicate = db.scalar(select(MentorshipRequest).where(
        MentorshipRequest.student_id == user.id,
        MentorshipRequest.mentor_teacher_id == mentor.id,
        MentorshipRequest.status.in_([RequestStatus.PENDING, RequestStatus.CONFIRMED])))
    if duplicate:
        raise HTTPException(409, "You already have an active mentorship request with this mentor")
    m = MentorshipRequest(student_id=user.id, **payload.model_dump())
    db.add(m); db.flush()
    ensure_gamification_catalog(db)
    _grant_badge(db, user.id, "researcher")
    log_activity(db, user.id, "mentorship_requested", "mentorship", m.id)
    notify(db, mentor.user_id, "mentorship_request", "New mentorship request",
           f"{user.full_name} requested research mentorship in {payload.research_domain}.",
           "/research")
    db.commit(); db.refresh(m)
    return mentorship_out(db, m)


@router.get("/mentorships/mine")
def my_mentorships(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == Role.STUDENT:
        rows = db.scalars(select(MentorshipRequest).where(
            MentorshipRequest.student_id == user.id)
            .order_by(MentorshipRequest.created_at.desc())).all()
    elif user.role == Role.TEACHER and user.teacher_profile:
        rows = db.scalars(select(MentorshipRequest).where(
            MentorshipRequest.mentor_teacher_id == user.teacher_profile.id)
            .order_by(MentorshipRequest.created_at.desc())).all()
    else:
        raise HTTPException(403, "Only students and mentors have mentorships")
    return {"items": [mentorship_out(db, m) for m in rows]}


def _mentorship_for(db: Session, mentorship_id: str, user: User) -> MentorshipRequest:
    m = db.get(MentorshipRequest, mentorship_id)
    if m is None:
        raise HTTPException(404, "Mentorship not found")
    mentor = db.get(TeacherProfile, m.mentor_teacher_id)
    if user.id not in (m.student_id, mentor.user_id if mentor else None) \
            and user.role != Role.ADMIN:
        raise HTTPException(404, "Mentorship not found")
    return m


@router.post("/mentorships/{mentorship_id}/decision")
def mentorship_decision(mentorship_id: str, payload: dict, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    m = _mentorship_for(db, mentorship_id, user)
    mentor = db.get(TeacherProfile, m.mentor_teacher_id)
    decision = str(payload.get("decision", ""))
    transitions = {
        "confirm": (RequestStatus.PENDING, RequestStatus.CONFIRMED, mentor.user_id),
        "reject": (RequestStatus.PENDING, RequestStatus.REJECTED, mentor.user_id),
        "cancel": (None, RequestStatus.CANCELLED, None),
        "complete": (RequestStatus.CONFIRMED, RequestStatus.COMPLETED, mentor.user_id),
    }
    if decision not in transitions:
        raise HTTPException(400, "decision must be confirm, reject, cancel or complete")
    required_from, target, actor_id = transitions[decision]
    if actor_id and user.id != actor_id:
        raise HTTPException(403, "Only the mentor can make this decision")
    if decision == "cancel" and user.id not in (m.student_id, mentor.user_id):
        raise HTTPException(403, "Only the student or mentor can cancel")
    if required_from and m.status != required_from:
        raise HTTPException(409, f"Cannot {decision} a mentorship in status {m.status.value}")
    if decision == "cancel" and m.status not in (RequestStatus.PENDING, RequestStatus.CONFIRMED):
        raise HTTPException(409, f"Cannot cancel a mentorship in status {m.status.value}")
    m.status = target
    m.decided_at = datetime.now(timezone.utc)
    other = mentor.user_id if user.id == m.student_id else m.student_id
    notify(db, other, "mentorship_update", f"Mentorship {target.value.lower()}",
           f"A research mentorship was {target.value.lower()}.", "/research")
    audit(db, user, f"mentorship.{decision}", "mentorship", m.id)
    db.commit()
    return mentorship_out(db, m)


@router.post("/mentorships/{mentorship_id}/sessions", status_code=201)
def schedule_session(mentorship_id: str, payload: MentorshipSessionIn,
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    m = _mentorship_for(db, mentorship_id, user)
    mentor = db.get(TeacherProfile, m.mentor_teacher_id)
    if user.id not in (m.student_id, mentor.user_id if mentor else None):
        raise HTTPException(403, "Only mentorship participants can schedule sessions")
    if m.status != RequestStatus.CONFIRMED:
        raise HTTPException(409, "Sessions can only be scheduled for confirmed mentorships")
    start = _aware(payload.starts_at)
    now = datetime.now(timezone.utc)
    if start < now:
        raise HTTPException(400, "Session must be in the future")
    if start > now + timedelta(days=365):
        raise HTTPException(400, "Session must be within the next year")
    upcoming = db.scalar(select(func.count()).select_from(MentorshipSession).where(
        MentorshipSession.mentorship_id == m.id,
        MentorshipSession.status == RequestStatus.CONFIRMED,
        MentorshipSession.starts_at >= now)) or 0
    if upcoming >= 20:
        raise HTTPException(409, "Too many upcoming sessions for this mentorship")
    session = MentorshipSession(
        mentorship_id=m.id, scheduled_by=user.id, starts_at=start,
        ends_at=start + timedelta(minutes=payload.duration_minutes),
        agenda=payload.agenda)
    db.add(session); db.flush()
    mentor = db.get(TeacherProfile, m.mentor_teacher_id)
    other = mentor.user_id if user.id == m.student_id else m.student_id
    notify(db, other, "mentorship_session", "Mentorship session scheduled",
           f"A session is scheduled for {start.isoformat()}.", "/research")
    db.commit(); db.refresh(session)
    return session_out(session)


def session_out(s: MentorshipSession) -> dict:
    return {"id": s.id, "mentorship_id": s.mentorship_id,
            "starts_at": s.starts_at.isoformat(), "ends_at": s.ends_at.isoformat(),
            "agenda": s.agenda, "status": s.status.value,
            "progress_note": s.progress_note}


@router.get("/mentorships/{mentorship_id}/sessions")
def list_sessions(mentorship_id: str, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    m = _mentorship_for(db, mentorship_id, user)
    rows = db.scalars(select(MentorshipSession).where(
        MentorshipSession.mentorship_id == m.id)
        .order_by(MentorshipSession.starts_at)).all()
    return {"items": [session_out(s) for s in rows]}


@router.post("/mentorships/{mentorship_id}/sessions/{session_id}/complete")
def complete_session(mentorship_id: str, session_id: str, payload: dict,
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    m = _mentorship_for(db, mentorship_id, user)
    mentor = db.get(TeacherProfile, m.mentor_teacher_id)
    if mentor is None or user.id != mentor.user_id:
        # Only the mentor attests completion — otherwise a student could
        # schedule+complete sessions in a loop and farm XP.
        raise HTTPException(403, "Only the mentor can complete a session")
    session = db.get(MentorshipSession, session_id)
    if session is None or session.mentorship_id != m.id:
        raise HTTPException(404, "Session not found")
    if session.status == RequestStatus.COMPLETED:
        raise HTTPException(409, "Session already completed")
    if m.status != RequestStatus.CONFIRMED:
        raise HTTPException(409, "Mentorship is not confirmed")
    if session.status != RequestStatus.CONFIRMED:
        raise HTTPException(409, "Session is not confirmed")
    if _aware(session.starts_at) > datetime.now(timezone.utc):
        raise HTTPException(409, "Session has not started yet")
    session.status = RequestStatus.COMPLETED
    session.progress_note = str(payload.get("progress_note") or "")[:2000] or None
    award_xp(db, m.student_id, "mentorship_session", f"mentorship-session:{session.id}",
             "Research mentorship session")
    log_activity(db, m.student_id, "mentorship_session_completed", "mentorship", m.id)
    db.commit()
    return session_out(session)


@router.get("/goals")
def list_research_goals(db: Session = Depends(get_db), user: User = Depends(student_only)):
    rows = db.scalars(select(ResearchGoal).where(
        ResearchGoal.student_id == user.id).order_by(ResearchGoal.created_at.desc())).all()
    return {"items": [research_goal_out(g) for g in rows]}


def research_goal_out(g: ResearchGoal) -> dict:
    return {"id": g.id, "title": g.title, "description": g.description,
            "mentorship_id": g.mentorship_id, "status": g.status.value,
            "progress_percent": g.progress_percent}


@router.post("/goals", status_code=201)
def create_research_goal(payload: ResearchGoalIn, db: Session = Depends(get_db),
                         user: User = Depends(student_only)):
    if payload.mentorship_id:
        _mentorship_for(db, payload.mentorship_id, user)
    goal = ResearchGoal(student_id=user.id, **payload.model_dump())
    db.add(goal); db.commit(); db.refresh(goal)
    return research_goal_out(goal)


@router.patch("/goals/{goal_id}")
def update_research_goal(goal_id: str, payload: ResearchGoalUpdateIn,
                         db: Session = Depends(get_db), user: User = Depends(student_only)):
    goal = db.get(ResearchGoal, goal_id)
    if goal is None or goal.student_id != user.id:
        raise HTTPException(404, "Research goal not found")
    if payload.progress_percent is not None:
        goal.progress_percent = payload.progress_percent
    if payload.status:
        try:
            goal.status = GoalStatus(payload.status)
        except ValueError:
            raise HTTPException(400, "Invalid goal status")
    if goal.progress_percent >= 100:
        goal.status = GoalStatus.COMPLETED
    db.commit(); db.refresh(goal)
    return research_goal_out(goal)


# ----------------------------------------------------------------- projects ---
def _project_for(db: Session, project_id: str, user: User) -> ResearchProject:
    project = db.get(ResearchProject, project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    member = db.scalar(select(ResearchProjectMember).where(
        ResearchProjectMember.project_id == project.id,
        ResearchProjectMember.user_id == user.id))
    if project.owner_id != user.id and member is None and user.role != Role.ADMIN:
        raise HTTPException(404, "Project not found")
    return project


def project_out(db: Session, p: ResearchProject) -> dict:
    members = db.scalars(select(ResearchProjectMember).where(
        ResearchProjectMember.project_id == p.id)).all()
    docs = db.scalars(select(ResearchDocument).where(
        ResearchDocument.project_id == p.id)).all()
    return {"id": p.id, "title": p.title, "description": p.description,
            "domain": p.domain, "owner_id": p.owner_id,
            "mentorship_id": p.mentorship_id,
            "members": [{"user_id": m.user_id, "role_in_project": m.role_in_project,
                         "full_name": (db.get(User, m.user_id).full_name
                                       if db.get(User, m.user_id) else None)}
                        for m in members],
            "documents": [{"id": d.id, "title": d.title,
                           "original_filename": d.original_filename,
                           "size_bytes": d.size_bytes} for d in docs]}


@router.post("/projects", status_code=201)
def create_project(payload: ResearchProjectIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    if user.role not in (Role.STUDENT, Role.TEACHER):
        raise HTTPException(403, "Only students and teachers create research projects")
    if payload.mentorship_id:
        _mentorship_for(db, payload.mentorship_id, user)
    project = ResearchProject(owner_id=user.id, **payload.model_dump())
    db.add(project); db.flush()
    db.add(ResearchProjectMember(project_id=project.id, user_id=user.id,
                                 role_in_project="OWNER"))
    db.commit(); db.refresh(project)
    return project_out(db, project)


@router.get("/projects/mine")
def my_projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    member_ids = db.scalars(select(ResearchProjectMember.project_id).where(
        ResearchProjectMember.user_id == user.id)).all()
    rows = db.scalars(select(ResearchProject).where(
        ResearchProject.id.in_(member_ids) if member_ids else ResearchProject.id.is_(None))
        .order_by(ResearchProject.created_at.desc())).all()
    return {"items": [project_out(db, p) for p in rows]}


@router.get("/projects/{project_id}")
def project_detail(project_id: str, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    return project_out(db, _project_for(db, project_id, user))


@router.post("/projects/{project_id}/members", status_code=201)
def add_member(project_id: str, payload: ProjectMemberIn, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    project = _project_for(db, project_id, user)
    if project.owner_id != user.id:
        raise HTTPException(403, "Only the project owner can add collaborators")
    member_user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if member_user is None or member_user.status.value != "ACTIVE":
        raise HTTPException(404, "No SkillBridge account with that email")
    if db.scalar(select(ResearchProjectMember).where(
            ResearchProjectMember.project_id == project.id,
            ResearchProjectMember.user_id == member_user.id)):
        raise HTTPException(409, "Already a project member")
    db.add(ResearchProjectMember(project_id=project.id, user_id=member_user.id))
    notify(db, member_user.id, "research_project", "Added to a research project",
           f"You were added to '{project.title}'.", "/research")
    db.commit()
    return project_out(db, project)


@router.post("/projects/{project_id}/documents", status_code=201)
async def upload_document(project_id: str, title: str = Form(...),
                          file: UploadFile = File(...), db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    project = _project_for(db, project_id, user)
    data, ext = await validate_upload(file, DOCUMENT_TYPES)
    key = get_storage().save("private", data, ext)
    doc = ResearchDocument(project_id=project.id, uploaded_by=user.id, title=title[:200],
                           storage_key=key, original_filename=(file.filename or "document")[:255],
                           content_type=file.content_type, size_bytes=len(data))
    db.add(doc); db.commit(); db.refresh(doc)
    return {"id": doc.id, "title": doc.title}


@router.get("/projects/{project_id}/documents/{document_id}/download")
def download_document(project_id: str, document_id: str, db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    project = _project_for(db, project_id, user)  # membership enforced
    doc = db.get(ResearchDocument, document_id)
    if doc is None or doc.project_id != project.id:
        raise HTTPException(404, "Document not found")
    data = get_storage().read("private", doc.storage_key)
    safe = "".join(c for c in doc.original_filename if c.isalnum() or c in "._-") or "document"
    return Response(content=data, media_type=doc.content_type,
                    headers={"Content-Disposition": f'attachment; filename="{safe}"'})
