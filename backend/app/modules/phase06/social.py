"""Phase 06 LMS interaction: course announcements, lesson discussions,
content reports and moderation (teacher hides own-course content; admin
works the reported queue). All audited."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.deps import get_current_user, require_roles
from app.core.phase2 import rate_limit
from app.db.models import Report, ReportStatus, Role, TeacherService, User
from app.db.models_phase06 import DiscussionReply, DiscussionThread
from app.db.models_phase2 import Announcement, Lesson
from app.db.session import get_db
from app.modules.phase06.common import (
    audit_admin, can_access_content, get_course, is_owner, iso,
    notify_enrolled, require_content_access, require_owner,
    require_owner_or_admin, sanitize_text)
from app.modules.phase06.schemas import (AnnouncementIn, ReasonIn,
                                         ReportDecisionIn, ReportIn, ReplyIn,
                                         ThreadIn)

router = APIRouter(prefix="/lms", tags=["lms-interaction"])
teacher_only = require_roles(Role.TEACHER)
admin_only = require_roles(Role.ADMIN)


def announcement_out(a: Announcement) -> dict:
    return {"id": a.id, "course_id": a.course_service_id, "title": a.title,
            "body": a.body, "created_by": a.created_by,
            "is_hidden": a.is_hidden, "created_at": iso(a.created_at)}


@router.post("/courses/{course_id}/announcements", status_code=201)
def create_announcement(course_id: str, payload: AnnouncementIn,
                        db: Session = Depends(get_db),
                        user: User = Depends(teacher_only)):
    course = get_course(db, course_id)
    require_owner(course, user)
    announcement = Announcement(created_by=user.id, title=payload.title,
                                body=sanitize_text(payload.body),
                                course_service_id=course.id)
    db.add(announcement)
    db.flush()
    notified = notify_enrolled(
        db, course, "course_announcement", payload.title,
        f"Announcement in '{course.title}'.", f"/courses/{course.id}")
    audit(db, user, "lms.announcement_create", "course_announcement",
          announcement.id)
    db.commit()
    db.refresh(announcement)
    data = announcement_out(announcement)
    data["notified_students"] = notified
    return data


@router.get("/courses/{course_id}/announcements")
def list_announcements(course_id: str, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    require_content_access(db, course, user)
    rows = db.scalars(select(Announcement).where(
        Announcement.course_service_id == course.id)
        .order_by(Announcement.created_at.desc())).all()
    owner_or_admin = user.role == Role.ADMIN or is_owner(course, user)
    items = [announcement_out(a) for a in rows
             if owner_or_admin or not a.is_hidden]
    return {"items": items, "total": len(items)}


def _get_announcement(db: Session, announcement_id: str) -> Announcement:
    announcement = db.get(Announcement, announcement_id)
    if announcement is None or not announcement.course_service_id:
        raise HTTPException(404, "Announcement not found")
    return announcement


@router.patch("/announcements/{announcement_id}")
def update_announcement(announcement_id: str, payload: AnnouncementIn,
                        db: Session = Depends(get_db),
                        user: User = Depends(teacher_only)):
    announcement = _get_announcement(db, announcement_id)
    course = get_course(db, announcement.course_service_id)
    require_owner(course, user)
    announcement.title = payload.title
    announcement.body = sanitize_text(payload.body)
    db.commit()
    return announcement_out(announcement)


@router.delete("/announcements/{announcement_id}")
def delete_announcement(announcement_id: str, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    announcement = _get_announcement(db, announcement_id)
    course = get_course(db, announcement.course_service_id)
    require_owner_or_admin(course, user)
    db.delete(announcement)
    audit(db, user, "lms.announcement_delete", "course_announcement",
          announcement_id)
    db.commit()
    return {"detail": "Announcement deleted"}


@router.post("/announcements/{announcement_id}/hide")
def hide_announcement(announcement_id: str, payload: ReasonIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(get_current_user)):
    announcement = _get_announcement(db, announcement_id)
    course = get_course(db, announcement.course_service_id)
    require_owner_or_admin(course, user)
    announcement.is_hidden = True
    audit(db, user, "lms.announcement_hide", "course_announcement",
          announcement.id, payload.reason)
    db.commit()
    return announcement_out(announcement)


@router.post("/announcements/{announcement_id}/unhide")
def unhide_announcement(announcement_id: str, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    announcement = _get_announcement(db, announcement_id)
    course = get_course(db, announcement.course_service_id)
    require_owner_or_admin(course, user)
    announcement.is_hidden = False
    db.commit()
    return announcement_out(announcement)


# --------------------------------------------------------------- discussions --
def reply_out(db: Session, reply: DiscussionReply) -> dict:
    author = db.get(User, reply.author_id)
    return {"id": reply.id, "thread_id": reply.thread_id,
            "author_id": reply.author_id,
            "author_name": author.full_name if author else None,
            "body": reply.body, "is_hidden": reply.is_hidden,
            "created_at": iso(reply.created_at)}


def thread_out(db: Session, thread: DiscussionThread,
               include_replies: bool = False,
               viewer: User | None = None) -> dict:
    author = db.get(User, thread.author_id)
    replies = db.scalars(select(DiscussionReply).where(
        DiscussionReply.thread_id == thread.id)
        .order_by(DiscussionReply.created_at)).all()
    course = db.get(TeacherService, thread.course_service_id)
    moderator = bool(viewer and (viewer.role == Role.ADMIN
                                 or (course and is_owner(course, viewer))))
    visible_replies = [r for r in replies if moderator or not r.is_hidden]
    data = {"id": thread.id, "course_id": thread.course_service_id,
            "lesson_id": thread.lesson_id, "author_id": thread.author_id,
            "author_name": author.full_name if author else None,
            "title": thread.title, "body": thread.body,
            "is_hidden": thread.is_hidden,
            "replies_count": len(visible_replies),
            "created_at": iso(thread.created_at)}
    if include_replies:
        data["replies"] = [reply_out(db, r) for r in visible_replies]
    return data


def _get_thread(db: Session, thread_id: str) -> DiscussionThread:
    thread = db.get(DiscussionThread, thread_id)
    if thread is None:
        raise HTTPException(404, "Discussion not found")
    return thread


@router.post("/courses/{course_id}/discussions", status_code=201,
             dependencies=[Depends(rate_limit("lms-discussion", limit=30))])
def create_thread(course_id: str, payload: ThreadIn, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    require_content_access(db, course, user)
    if payload.lesson_id:
        lesson = db.get(Lesson, payload.lesson_id)
        from app.db.models_phase2 import CourseModule
        module = db.get(CourseModule, lesson.module_id) if lesson else None
        if lesson is None or module is None or module.course_service_id != course.id:
            raise HTTPException(404, "Lesson not found in this course")
    thread = DiscussionThread(course_service_id=course.id,
                              lesson_id=payload.lesson_id, author_id=user.id,
                              title=payload.title,
                              body=sanitize_text(payload.body))
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return thread_out(db, thread, viewer=user)


@router.get("/courses/{course_id}/discussions")
def list_threads(course_id: str, lesson_id: str | None = None,
                 db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    course = get_course(db, course_id)
    require_content_access(db, course, user)
    query = select(DiscussionThread).where(
        DiscussionThread.course_service_id == course.id)
    if lesson_id:
        query = query.where(DiscussionThread.lesson_id == lesson_id)
    rows = db.scalars(query.order_by(DiscussionThread.created_at.desc())).all()
    moderator = user.role == Role.ADMIN or is_owner(course, user)
    items = [thread_out(db, t, viewer=user) for t in rows
             if moderator or not t.is_hidden]
    return {"items": items, "total": len(items)}


@router.get("/discussions/{thread_id}")
def thread_detail(thread_id: str, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    thread = _get_thread(db, thread_id)
    course = get_course(db, thread.course_service_id)
    require_content_access(db, course, user)
    moderator = user.role == Role.ADMIN or is_owner(course, user)
    if thread.is_hidden and not moderator and thread.author_id != user.id:
        raise HTTPException(404, "Discussion not found")
    return thread_out(db, thread, include_replies=True, viewer=user)


@router.post("/discussions/{thread_id}/replies", status_code=201,
             dependencies=[Depends(rate_limit("lms-discussion", limit=30))])
def create_reply(thread_id: str, payload: ReplyIn, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    thread = _get_thread(db, thread_id)
    course = get_course(db, thread.course_service_id)
    require_content_access(db, course, user)
    if thread.is_hidden:
        raise HTTPException(404, "Discussion not found")
    reply = DiscussionReply(thread_id=thread.id, author_id=user.id,
                            body=sanitize_text(payload.body))
    db.add(reply)
    db.flush()
    if thread.author_id != user.id:
        notify(db, thread.author_id, "discussion_reply", "New discussion reply",
               f"{user.full_name} replied to '{thread.title}'.",
               f"/courses/{course.id}")
    db.commit()
    db.refresh(reply)
    return reply_out(db, reply)


@router.post("/discussions/{thread_id}/hide")
def hide_thread(thread_id: str, payload: ReasonIn, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    thread = _get_thread(db, thread_id)
    course = get_course(db, thread.course_service_id)
    require_owner_or_admin(course, user)
    thread.is_hidden = True
    thread.hidden_by = user.id
    thread.hidden_reason = payload.reason
    audit(db, user, "lms.discussion_hide", "discussion_thread", thread.id,
          payload.reason)
    db.commit()
    return thread_out(db, thread, viewer=user)


@router.post("/discussion-replies/{reply_id}/hide")
def hide_reply(reply_id: str, payload: ReasonIn, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    reply = db.get(DiscussionReply, reply_id)
    if reply is None:
        raise HTTPException(404, "Reply not found")
    thread = _get_thread(db, reply.thread_id)
    course = get_course(db, thread.course_service_id)
    require_owner_or_admin(course, user)
    reply.is_hidden = True
    reply.hidden_by = user.id
    reply.hidden_reason = payload.reason
    audit(db, user, "lms.discussion_reply_hide", "discussion_reply", reply.id,
          payload.reason)
    db.commit()
    return reply_out(db, reply)


@router.delete("/discussions/{thread_id}")
def delete_thread(thread_id: str, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    thread = _get_thread(db, thread_id)
    course = get_course(db, thread.course_service_id)
    if thread.author_id != user.id:
        require_owner_or_admin(course, user)
    db.delete(thread)
    audit(db, user, "lms.discussion_delete", "discussion_thread", thread_id)
    db.commit()
    return {"detail": "Discussion deleted"}


@router.delete("/discussion-replies/{reply_id}")
def delete_reply(reply_id: str, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    reply = db.get(DiscussionReply, reply_id)
    if reply is None:
        raise HTTPException(404, "Reply not found")
    thread = _get_thread(db, reply.thread_id)
    course = get_course(db, thread.course_service_id)
    if reply.author_id != user.id:
        require_owner_or_admin(course, user)
    db.delete(reply)
    db.commit()
    return {"detail": "Reply deleted"}


# ------------------------------------------------------------------- reports --
def _report_target(db: Session, target_type: str, target_id: str):
    if target_type == "discussion_thread":
        return db.get(DiscussionThread, target_id)
    if target_type == "discussion_reply":
        return db.get(DiscussionReply, target_id)
    if target_type == "course_announcement":
        return db.get(Announcement, target_id)
    if target_type == "course":
        course = db.get(TeacherService, target_id)
        return course if course and course.kind.value == "COURSE" else None
    return None


@router.post("/reports", status_code=201,
             dependencies=[Depends(rate_limit("lms-report", limit=20))])
def report_content(payload: ReportIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    if _report_target(db, payload.target_type, payload.target_id) is None:
        raise HTTPException(404, "Reported content not found")
    report = Report(reporter_id=user.id, target_type=payload.target_type,
                    target_id=payload.target_id, reason=payload.reason)
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"id": report.id, "target_type": report.target_type,
            "target_id": report.target_id, "status": report.status.value,
            "created_at": iso(report.created_at)}


@router.get("/admin/reports")
def admin_reports(status: str | None = None, db: Session = Depends(get_db),
                  admin: User = Depends(admin_only)):
    query = select(Report).where(Report.target_type.in_(
        ("discussion_thread", "discussion_reply", "course_announcement",
         "course"))).order_by(Report.created_at.desc())
    if status:
        try:
            query = query.where(Report.status == ReportStatus(status.upper()))
        except ValueError:
            raise HTTPException(400, "status must be open, reviewing, resolved or dismissed")
    rows = db.scalars(query).all()
    items = []
    for r in rows:
        reporter = db.get(User, r.reporter_id)
        items.append({"id": r.id, "reporter_id": r.reporter_id,
                      "reporter_name": reporter.full_name if reporter else None,
                      "target_type": r.target_type, "target_id": r.target_id,
                      "reason": r.reason, "status": r.status.value.lower(),
                      "resolution_note": r.resolution_note,
                      "created_at": iso(r.created_at)})
    return {"items": items, "total": len(items)}


@router.post("/admin/reports/{report_id}/decision")
def decide_report(report_id: str, payload: ReportDecisionIn,
                  db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    target = _report_target(db, report.target_type, report.target_id)
    if payload.decision in ("hide", "remove") and target is not None:
        if report.target_type in ("discussion_thread", "discussion_reply",
                                  "course_announcement"):
            if payload.decision == "hide":
                target.is_hidden = True
                if hasattr(target, "hidden_by"):
                    target.hidden_by = admin.id
                    target.hidden_reason = payload.note
            else:
                db.delete(target)
        elif report.target_type == "course" and payload.decision == "hide":
            from app.db.models import ListingStatus
            target.status = ListingStatus.SUSPENDED
            target.moderation_note = payload.note or "Suspended after report review"
        elif report.target_type == "course" and payload.decision == "remove":
            from app.db.models import ListingStatus
            target.status = ListingStatus.ARCHIVED
            target.moderation_note = payload.note or "Archived after report review"
    report.status = (ReportStatus.DISMISSED if payload.decision == "dismiss"
                     else ReportStatus.RESOLVED)
    report.resolution_note = payload.note
    audit_admin(db, admin, f"lms.report_{payload.decision}", "report",
                report.id, f"{report.target_type}:{report.target_id} {payload.note or ''}")
    db.commit()
    return {"id": report.id, "status": report.status.value.lower(),
            "decision": payload.decision}
