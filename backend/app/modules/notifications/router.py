"""Notifications module (in-app; transactional email queued via the email worker)."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.models import Notification, User
from app.db.session import get_db
from app.serializers import notification_out

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(page: int = Query(1, ge=1),
                       page_size: int = Query(100, ge=1, le=200),
                       db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.created_at.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.is_read.is_(False))) or 0
    total = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id)) or 0
    return {"items": [notification_out(n) for n in rows], "unread": unread,
            "total": total, "page": page, "page_size": page_size}


@router.post("/{notification_id}/read")
def mark_read(notification_id: str, db: Session = Depends(get_db),
              user: User = Depends(get_current_user)):
    row = db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    row.is_read = True; db.commit()
    return {"detail": "Marked read"}


@router.post("/read-all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.execute(update(Notification).where(Notification.user_id == user.id)
               .values(is_read=True))
    db.commit()
    return {"detail": "All notifications marked read"}
