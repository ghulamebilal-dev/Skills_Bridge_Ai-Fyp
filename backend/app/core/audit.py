"""Audit trail + notifications.

`audit()` writes the immutable admin/auth action trail.
`notify()` creates the in-app notification AND sends a branded transactional
email through the shared email service (retries + delivery row). Email failure
never breaks or rolls back the in-app notification.
"""
import logging

from sqlalchemy.orm import Session

from app.db.models import AuditLog, Notification, User

log = logging.getLogger("skillbridge.notify")


def audit(db: Session, actor: User | None, action: str, entity_type: str,
          entity_id: str | None = None, detail: str | None = None) -> None:
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action,
                    entity_type=entity_type, entity_id=entity_id, detail=detail))


def notify(db: Session, user_id: str, kind: str, title: str, body: str,
           link: str | None = None, *, email: bool = True,
           template: str = "notification",
           context: dict | None = None) -> None:
    """Persist an in-app notification and deliver its email counterpart.

    The notification row is flushed first so the email delivery row can use
    `notification:{id}` as an idempotent dedupe key. Email is best-effort:
    failures are recorded on the delivery row, never raised to the caller.
    """
    row = Notification(user_id=user_id, kind=kind, title=title, body=body,
                       link=link)
    db.add(row)
    if not email:
        return
    try:
        db.flush()
        user = db.get(User, user_id)
        if user is None or not user.email:
            return
        from app.core.email import enqueue_email
        payload = {
            "full_name": user.full_name,
            "subject": title, "heading": title, "message": body,
            "action_url": link, "link": link,
            "action_label": "Open SkillBridge AI",
        }
        if context:
            payload.update(context)
        enqueue_email(
            db, to=user.email, template=template, user_id=user.id,
            dedupe_key=f"notification:{row.id}", context=payload)
    except Exception:  # delivery diagnostics must never break the workflow
        log.warning("Notification email dispatch failed for user=%s", user_id)
