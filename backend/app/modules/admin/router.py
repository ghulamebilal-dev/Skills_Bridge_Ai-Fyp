"""Administration & Verification module. Every mutating action writes an audit log."""
from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.audit import audit, notify
from app.core.deps import require_roles
from app.core.email import EMAIL_DELIVERY_STATUSES
from app.core.storage import get_storage
from app.db.models import (AccountStatus, ActionToken, AuditLog, Booking, ContactMessage,
                           CredentialStatus, ListingStatus, Notification,
                           PsychologistProfile, RefreshToken, Report, ReportStatus,
                           ResearcherProfile, Role, TeacherCredential,
                           TeacherProfile, TeacherService, TrialRequest, User,
                           VerificationStatus)
from app.db.models_phase2 import PaymentStatus, PaymentTransaction
from app.db.models_prod import EmailDelivery, WebhookEvent
from app.db.session import get_db
from app.schemas import AdminDecisionIn
from app.serializers import booking_out, notification_out, service_out, teacher_card, user_out

router = APIRouter(prefix="/admin", tags=["admin"])
admin_only = require_roles(Role.ADMIN)


@router.get("/stats")
def stats(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0
    return {
        "users_total": count(User),
        "students": count(User, User.role == Role.STUDENT),
        "teachers": count(User, User.role == Role.TEACHER),
        "psychologists": count(User, User.role == Role.PSYCHOLOGIST),
        "researchers": count(User, User.role == Role.RESEARCHER),
        "verification_pending": (
            count(TeacherProfile, TeacherProfile.verification_status.in_(
                (VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW)))
            + count(PsychologistProfile, PsychologistProfile.verification_status.in_(
                (VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW)))
            + count(ResearcherProfile, ResearcherProfile.verification_status.in_(
                (VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW)))),
        "teachers_verified": count(TeacherProfile, TeacherProfile.verification_status == VerificationStatus.VERIFIED),
        "teachers_pending": count(TeacherProfile, TeacherProfile.verification_status.in_(
            (VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW))),
        "listings_pending": count(TeacherService, TeacherService.status == ListingStatus.PENDING_REVIEW),
        "bookings_total": count(Booking), "trials_total": count(TrialRequest),
        "reports_open": count(Report, Report.status == ReportStatus.OPEN),
        "contact_unhandled": count(ContactMessage, ContactMessage.is_handled.is_(False)),
    }


@router.get("/users")
def list_users(role: Role | None = None, q: str | None = None,
               page: int = Query(default=1, ge=1), page_size: int = Query(default=25, ge=1, le=100),
               db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    query = select(User)
    if role:
        query = query.where(User.role == role)
    if q:
        query = query.where(User.full_name.ilike(f"%{q}%") | User.email.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(User.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [user_out(u) for u in rows], "total": total, "page": page}


@router.post("/users/{user_id}/status")
def set_user_status(user_id: str, payload: AdminDecisionIn, db: Session = Depends(get_db),
                    admin: User = Depends(admin_only)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    if user.id == admin.id:
        raise HTTPException(400, "You cannot change your own account status")
    mapping = {"suspend": AccountStatus.SUSPENDED, "activate": AccountStatus.ACTIVE,
               "disable": AccountStatus.DISABLED}
    if payload.decision not in mapping:
        raise HTTPException(400, "Decision must be suspend, activate or disable")
    user.status = mapping[payload.decision]
    if user.status != AccountStatus.ACTIVE:
        # Suspension/disable revokes every refresh session and pending 2FA.
        now = datetime.now(timezone.utc)
        for rt in db.scalars(select(RefreshToken).where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None))).all():
            rt.revoked_at = now
        for tok in db.scalars(select(ActionToken).where(
                ActionToken.user_id == user.id,
                ActionToken.used_at.is_(None),
                ActionToken.purpose.like("2fa:%"))).all():
            tok.used_at = now
    audit(db, admin, f"admin.user_{payload.decision}", "user", user.id, payload.note)
    note = (payload.note or "").strip()
    body = (f"Your account is now {user.status.value.lower()}."
            + (f" Reason: {note}" if note else ""))
    notify(db, user.id, "account_status", "Account status updated",
           body, "/settings")
    db.commit()
    return user_out(user)


@router.get("/verification-queue")
def verification_queue(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    rows = db.scalars(
        select(TeacherProfile).options(joinedload(TeacherProfile.user),
                                       joinedload(TeacherProfile.credentials),
                                       joinedload(TeacherProfile.subjects),
                                       joinedload(TeacherProfile.skills),
                                       joinedload(TeacherProfile.levels),
                                       joinedload(TeacherProfile.services))
        .where(TeacherProfile.verification_status.in_(
            (VerificationStatus.PENDING, VerificationStatus.UNDER_REVIEW,
             VerificationStatus.REJECTED, VerificationStatus.SUSPENDED)))
        .order_by(TeacherProfile.created_at)).unique().all()
    items = []
    for t in rows:
        item = teacher_card(t)
        item["email"] = t.user.email
        item["credentials"] = [{"id": c.id, "title": c.title, "status": c.status.value,
                                "original_filename": c.original_filename} for c in t.credentials]
        items.append(item)
    return {"items": items}


@router.post("/teachers/{teacher_id}/verification")
def decide_teacher_verification(teacher_id: str, payload: AdminDecisionIn,
                                db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    teacher = db.get(TeacherProfile, teacher_id)
    if teacher is None:
        raise HTTPException(404, "Teacher not found")
    mapping = {"verify": VerificationStatus.VERIFIED, "reject": VerificationStatus.REJECTED,
               "suspend": VerificationStatus.SUSPENDED, "under_review": VerificationStatus.UNDER_REVIEW}
    if payload.decision not in mapping:
        raise HTTPException(400, "Decision must be verify, reject, suspend or under_review")
    note = (payload.note or "").strip() or None
    if payload.decision == "reject" and not note:
        raise HTTPException(400, "A reason (note) is required when rejecting verification")
    teacher.verification_status = mapping[payload.decision]
    teacher.verification_note = note
    audit(db, admin, f"admin.teacher_{payload.decision}", "teacher_profile", teacher.id, note)
    body = f"Your verification status is now {teacher.verification_status.value}."
    if note:
        body += f" Reason: {note}"
    notify(db, teacher.user_id, "verification", "Teacher verification update",
           body, "/dashboard/teacher", template="verification_update",
           context={"role_label": "teacher",
                    "verification_status": teacher.verification_status.value,
                    "note": note, "action_url": "/expert"})
    db.commit()
    return {"teacher_id": teacher.id, "verification_status": teacher.verification_status.value}


@router.get("/credentials/{credential_id}/download")
def download_credential(credential_id: str, db: Session = Depends(get_db),
                        admin: User = Depends(admin_only)):
    cred = db.get(TeacherCredential, credential_id)
    if cred is None:
        raise HTTPException(404, "Credential not found")
    data = get_storage().read("private", cred.storage_key)
    audit(db, admin, "admin.credential_download", "teacher_credential", cred.id); db.commit()
    safe_name = re.sub(r'[^A-Za-z0-9._-]', "_", cred.original_filename) or "document"
    return Response(content=data, media_type=cred.content_type, headers={
        "Content-Disposition": f'attachment; filename="{safe_name}"'})


@router.post("/credentials/{credential_id}/decision")
def decide_credential(credential_id: str, payload: AdminDecisionIn,
                      db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    cred = db.get(TeacherCredential, credential_id)
    if cred is None:
        raise HTTPException(404, "Credential not found")
    mapping = {"approve": CredentialStatus.APPROVED, "reject": CredentialStatus.REJECTED}
    if payload.decision not in mapping:
        raise HTTPException(400, "Decision must be approve or reject")
    cred.status = mapping[payload.decision]; cred.review_note = payload.note
    audit(db, admin, f"admin.credential_{payload.decision}", "teacher_credential", cred.id, payload.note)
    db.commit()
    return {"id": cred.id, "status": cred.status.value}


@router.get("/listings")
def list_listings(status: ListingStatus | None = ListingStatus.PENDING_REVIEW,
                  db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    query = select(TeacherService).options(
        joinedload(TeacherService.subject),
        joinedload(TeacherService.teacher).joinedload(TeacherProfile.user))
    if status:
        query = query.where(TeacherService.status == status)
    rows = db.scalars(query.order_by(TeacherService.created_at)).unique().all()
    items = []
    for s in rows:
        item = service_out(s, include_moderation=True); item["teacher_name"] = s.teacher.user.full_name
        item["teacher_verification"] = s.teacher.verification_status.value
        items.append(item)
    return {"items": items}


@router.post("/listings/{service_id}/decision")
def decide_listing(service_id: str, payload: AdminDecisionIn, db: Session = Depends(get_db),
                   admin: User = Depends(admin_only)):
    service = db.get(TeacherService, service_id)
    if service is None:
        raise HTTPException(404, "Listing not found")
    mapping = {"approve": ListingStatus.APPROVED, "reject": ListingStatus.REJECTED,
               "archive": ListingStatus.ARCHIVED}
    if payload.decision not in mapping:
        raise HTTPException(400, "Decision must be approve, reject or archive")
    service.status = mapping[payload.decision]; service.moderation_note = payload.note
    audit(db, admin, f"admin.listing_{payload.decision}", "teacher_service", service.id, payload.note)
    notify(db, service.teacher.user_id, "listing_moderation", "Listing moderation update",
           f"'{service.title}' is now {service.status.value}.", "/dashboard/teacher")
    db.commit()
    return service_out(service)


@router.get("/bookings")
def list_bookings(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    rows = db.scalars(select(Booking).order_by(Booking.created_at.desc()).limit(100)).all()
    return {"items": [booking_out(b) for b in rows]}


@router.get("/reports")
def list_reports(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    rows = db.scalars(select(Report).order_by(Report.created_at.desc())).all()
    return {"items": [{"id": r.id, "reporter_id": r.reporter_id, "target_type": r.target_type,
                       "target_id": r.target_id, "reason": r.reason, "status": r.status.value,
                       "created_at": r.created_at.isoformat()} for r in rows]}


@router.post("/reports/{report_id}/decision")
def decide_report(report_id: str, payload: AdminDecisionIn, db: Session = Depends(get_db),
                  admin: User = Depends(admin_only)):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(404, "Report not found")
    mapping = {"reviewing": ReportStatus.REVIEWING, "resolve": ReportStatus.RESOLVED,
               "dismiss": ReportStatus.DISMISSED}
    if payload.decision not in mapping:
        raise HTTPException(400, "Decision must be reviewing, resolve or dismiss")
    report.status = mapping[payload.decision]; report.resolution_note = payload.note
    audit(db, admin, f"admin.report_{payload.decision}", "report", report.id, payload.note)
    db.commit()
    return {"id": report.id, "status": report.status.value}


@router.get("/audit-logs")
def audit_logs(page: int = Query(default=1, ge=1),
               page_size: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db),
               admin: User = Depends(admin_only)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"id": a.id, "actor_id": a.actor_id, "action": a.action,
                       "entity_type": a.entity_type, "entity_id": a.entity_id,
                       "detail": a.detail, "created_at": a.created_at.isoformat()} for a in rows]}


@router.get("/contact-messages")
def contact_messages(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    rows = db.scalars(select(ContactMessage).order_by(ContactMessage.created_at.desc())).all()
    return {"items": [{"id": m.id, "name": m.name, "email": m.email, "subject": m.subject,
                       "body": m.body, "is_handled": m.is_handled,
                       "created_at": m.created_at.isoformat()} for m in rows]}


@router.post("/contact-messages/{message_id}/handled")
def mark_contact_handled(message_id: str, db: Session = Depends(get_db),
                         admin: User = Depends(admin_only)):
    msg = db.get(ContactMessage, message_id)
    if msg is None:
        raise HTTPException(404, "Message not found")
    msg.is_handled = True
    audit(db, admin, "admin.contact_handled", "contact_message", msg.id); db.commit()
    return {"detail": "Marked handled"}


@router.get("/notifications")
def admin_notifications(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    rows = db.scalars(select(Notification).where(Notification.user_id == admin.id)
                      .order_by(Notification.created_at.desc()).limit(50)).all()
    return {"items": [notification_out(n) for n in rows]}


# ------------------------------------------- Phase 01 unified verification --
_VERIFICATION_KINDS = {
    "teacher": (TeacherProfile, "/expert"),
    "psychologist": (PsychologistProfile, "/psychologist"),
    "researcher": (ResearcherProfile, "/researcher"),
}


@router.get("/payments")
def admin_payments(status: str | None = None, provider: str | None = None,
                   page: int = Query(default=1, ge=1),
                   page_size: int = Query(default=50, ge=1, le=200),
                   db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    """Operational payment/refund ledger for administrators (never card data)."""
    query = select(PaymentTransaction)
    if status:
        try:
            status_enum = PaymentStatus(status.upper())
        except ValueError as exc:
            raise HTTPException(400, "Unknown payment status") from exc
        query = query.where(PaymentTransaction.status == status_enum)
    if provider:
        query = query.where(PaymentTransaction.provider == provider)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(PaymentTransaction.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    payer_ids = {r.payer_id for r in rows}
    payers = {u.id: u for u in db.scalars(select(User).where(User.id.in_(payer_ids))).all()} \
        if payer_ids else {}

    def mode_of(t: PaymentTransaction) -> str:
        return ("sandbox" if t.provider == "sandbox"
                else "live" if not t.is_sandbox else "test")

    items = []
    for t in rows:
        payer = payers.get(t.payer_id)
        items.append({
            "id": t.id, "payer_id": t.payer_id,
            "payer_name": payer.full_name if payer else None,
            "payer_email": payer.email if payer else None,
            "booking_id": t.booking_id, "course_service_id": t.course_service_id,
            "amount_pkr": t.amount_pkr, "refunded_pkr": t.refunded_pkr,
            "status": t.status.value, "provider": t.provider,
            "mode": mode_of(t), "is_sandbox": t.is_sandbox,
            "description": t.description,
            "provider_reference": t.provider_reference,
            "provider_payment_reference": t.provider_payment_reference,
            "created_at": t.created_at.isoformat(),
        })
    # Summary over the full filtered set (not just this page).
    sub = query.order_by(None).subquery()
    agg = db.execute(select(sub.c.status, sub.c.provider, sub.c.is_sandbox,
                            func.count(sub.c.id),
                            func.coalesce(func.sum(sub.c.amount_pkr), 0),
                            func.coalesce(func.sum(sub.c.refunded_pkr), 0))
                     .group_by(sub.c.status, sub.c.provider,
                               sub.c.is_sandbox)).all()
    summary = {"gross_settled_pkr": 0, "refunded_pkr": 0, "net_pkr": 0,
               "pending_pkr": 0, "failed_count": 0, "transactions": total,
               "by_provider": {}}
    for st, prov, sandbox, count, gross, refunded in agg:
        entry = summary["by_provider"].setdefault(prov, {
            "provider": prov, "mode": "sandbox" if prov == "sandbox"
            else "test" if sandbox else "live",
            "count": 0, "gross_pkr": 0, "refunded_pkr": 0, "pending_pkr": 0})
        entry["count"] += int(count)
        if st in (PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED,
                  PaymentStatus.REFUNDED):
            summary["gross_settled_pkr"] += int(gross)
            summary["refunded_pkr"] += int(refunded)
            entry["gross_pkr"] += int(gross)
            entry["refunded_pkr"] += int(refunded)
        elif st == PaymentStatus.PENDING:
            summary["pending_pkr"] += int(gross)
            entry["pending_pkr"] += int(gross)
        elif st == PaymentStatus.FAILED:
            summary["failed_count"] += int(count)
    summary["net_pkr"] = summary["gross_settled_pkr"] - summary["refunded_pkr"]
    return {"items": items, "total": total, "page": page,
            "page_size": page_size, "summary": summary}


@router.get("/email-deliveries")
def admin_email_deliveries(status: str | None = None, template: str | None = None,
                           page: int = Query(default=1, ge=1),
                           page_size: int = Query(default=50, ge=1, le=200),
                           db: Session = Depends(get_db),
                           admin: User = Depends(admin_only)):
    """Transactional email delivery ledger (template, status, attempts, error).

    No message bodies, verification tokens, reset tokens or OTP codes are
    returned here; encrypted queue payloads are never serialized. The
    background worker advances queued -> processing -> sent/retrying/failed,
    and signed provider webhooks record delivered/bounced/complained.
    """
    query = select(EmailDelivery)
    if status:
        if status not in EMAIL_DELIVERY_STATUSES:
            raise HTTPException(
                400, "status must be one of: " + ", ".join(EMAIL_DELIVERY_STATUSES))
        query = query.where(EmailDelivery.status == status)
    if template:
        query = query.where(EmailDelivery.template == template)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(EmailDelivery.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    counts = dict(db.execute(select(EmailDelivery.status,
                                    func.count(EmailDelivery.id))
                             .group_by(EmailDelivery.status)).all())
    return {
        "items": [{
            "id": r.id, "user_id": r.user_id, "to_email": r.to_email,
            "template": r.template, "subject": r.subject,
            "status": r.status, "attempts": r.attempts,
            "max_attempts": r.max_attempts,
            "last_error": r.last_error,
            "message_id": r.message_id,
            "provider_message_id": r.provider_message_id,
            "next_attempt_at": r.next_attempt_at.isoformat() if r.next_attempt_at else None,
            "last_attempt_at": r.last_attempt_at.isoformat() if r.last_attempt_at else None,
            "sent_at": r.sent_at.isoformat() if r.sent_at else None,
            "delivered_at": r.delivered_at.isoformat() if r.delivered_at else None,
            "bounced_at": r.bounced_at.isoformat() if r.bounced_at else None,
            "complained_at": r.complained_at.isoformat() if r.complained_at else None,
            "created_at": r.created_at.isoformat(),
        } for r in rows],
        "total": total, "page": page, "page_size": page_size,
        "summary": {key: int(counts.get(key, 0)) for key in EMAIL_DELIVERY_STATUSES},
        "note": "Bodies and tokens are never stored in plaintext; encrypted "
                "payloads are cleared on sent/failed/delivered/bounced/"
                "complained. The worker retries transient SMTP failures with "
                "exponential backoff; provider webhooks update delivery status.",
    }


@router.get("/webhook-events")
def admin_webhook_events(event_type: str | None = None,
                         page: int = Query(default=1, ge=1),
                         page_size: int = Query(default=50, ge=1, le=200),
                         db: Session = Depends(get_db),
                         admin: User = Depends(admin_only)):
    query = select(WebhookEvent)
    if event_type:
        query = query.where(WebhookEvent.event_type == event_type)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(WebhookEvent.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{
        "id": r.id, "provider": r.provider, "event_id": r.event_id,
        "event_type": r.event_type, "status": r.status, "detail": r.detail,
        "created_at": r.created_at.isoformat(),
    } for r in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/verification-requests")
def verification_requests(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    """All professional verification requests (teacher, psychologist,
    researcher/mentor) awaiting or having received a decision."""
    items = []
    for kind, (model, _path) in _VERIFICATION_KINDS.items():
        rows = db.scalars(select(model).options(joinedload(model.user))
                          .order_by(model.created_at)).unique().all()
        for profile in rows:
            items.append({
                "id": profile.id, "kind": kind, "user_id": profile.user_id,
                "full_name": profile.user.full_name if profile.user else None,
                "email": profile.user.email if profile.user else None,
                "verification_status": profile.verification_status.value,
                "detail": (getattr(profile, "headline", None)
                           or getattr(profile, "specialization", None)
                           or getattr(profile, "institution", None)),
                "created_at": profile.created_at.isoformat(),
            })
    items.sort(key=lambda i: (i["verification_status"] == "VERIFIED", i["created_at"]))
    return {"items": items}


@router.post("/verification/{kind}/{profile_id}")
def decide_verification(kind: str, profile_id: str, payload: AdminDecisionIn,
                        db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    """Approve (verify) or reject a teacher / psychologist / researcher."""
    if kind not in _VERIFICATION_KINDS:
        raise HTTPException(404, "Unknown verification kind")
    model, dashboard = _VERIFICATION_KINDS[kind]
    profile = db.get(model, profile_id)
    if profile is None:
        raise HTTPException(404, f"{kind.title()} profile not found")
    mapping = {"verify": VerificationStatus.VERIFIED, "approve": VerificationStatus.VERIFIED,
               "reject": VerificationStatus.REJECTED,
               "suspend": VerificationStatus.SUSPENDED,
               "under_review": VerificationStatus.UNDER_REVIEW}
    if payload.decision not in mapping:
        raise HTTPException(400, "Decision must be verify, reject, suspend or under_review")
    note = (payload.note or "").strip() or None
    if payload.decision == "reject" and not note:
        raise HTTPException(400, "A reason (note) is required when rejecting verification")
    profile.verification_status = mapping[payload.decision]
    if hasattr(profile, "verification_note"):
        profile.verification_note = note
    audit(db, admin, f"admin.{kind}_{payload.decision}", f"{kind}_profile",
          profile.id, note)
    body = (f"Your {kind} verification status is now "
            f"{profile.verification_status.value}.")
    if note:
        body += f" Reason: {note}"
    notify(db, profile.user_id, "verification", "Verification update",
           body, dashboard, template="verification_update",
           context={"role_label": kind,
                    "verification_status": profile.verification_status.value,
                    "note": note,
                    "action_url": (f"/expert" if kind == "teacher"
                                   else f"/{kind}")})
    db.commit()
    return {"id": profile.id, "kind": kind,
            "verification_status": profile.verification_status.value}
