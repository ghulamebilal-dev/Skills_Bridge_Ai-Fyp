"""Student Management module: reports and public contact intake."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.models import ContactMessage, Report, User
from app.db.session import get_db
from app.schemas import ContactIn, ReportIn

router = APIRouter(tags=["students"])


@router.post("/reports", status_code=201)
def create_report(payload: ReportIn, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    report = Report(reporter_id=user.id, **payload.model_dump())
    db.add(report); db.commit(); db.refresh(report)
    return {"id": report.id, "status": report.status.value}


@router.post("/contact", status_code=201)
def contact(payload: ContactIn, db: Session = Depends(get_db)):
    msg = ContactMessage(**payload.model_dump())
    db.add(msg); db.commit()
    return {"detail": "Thanks — your message has been received."}
