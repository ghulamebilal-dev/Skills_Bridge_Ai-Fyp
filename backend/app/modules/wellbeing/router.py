"""Wellbeing & psychologist support — privacy-first.

Safety model (docs/WELLBEING_PRIVACY.md):
- Screening (PHQ-9 / GAD-7) is voluntary, consent-based, deterministic
  scoring only. It never diagnoses and no AI makes clinical decisions.
- A positive PHQ-9 self-harm item (Q9 > 0) immediately returns deterministic
  safety guidance with crisis contacts, independent of any model.
- Screening results: student only, plus a psychologist ONLY with explicit
  share consent. Teachers and admins never see scores or answers.
- Consultation notes: authoring psychologist only; student sees a note only
  if the psychologist shared it. Admins have no access.
- Gamification receives at most the student's own calm-mode flag.
"""
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.config import get_settings
from app.core.deps import get_current_user, require_roles
from app.core.phase2 import rate_limit
from app.db.models import (Availability, PsychologistProfile, Role, User,
                           VerificationStatus)
from app.db.models_phase2 import (ConsentRecord, ConsultationNote,
                                  PsychologistAvailability, RequestStatus,
                                  ScreeningResult, WellbeingAppointment)
from app.db.session import get_db
from app.schemas import AvailabilityIn
from app.schemas_phase2 import (AppointmentIn, ConsentIn, ConsultationNoteIn,
                                PsychologistProfileIn, ScreeningIn)
from app.serializers import availability_out

router = APIRouter(prefix="/wellbeing", tags=["wellbeing"])
student_only = require_roles(Role.STUDENT)
psych_only = require_roles(Role.PSYCHOLOGIST)

# Validated questionnaire wording (PHQ-9: Kroenke et al.; GAD-7: Spitzer et al.).
# Response scale for both: 0 Not at all, 1 Several days,
# 2 More than half the days, 3 Nearly every day. Recall period: last 2 weeks.
INSTRUMENTS = {
    "PHQ9": {
        "name": "PHQ-9",
        "intro": "Over the last 2 weeks, how often have you been bothered by any of the following problems?",
        "options": ["Not at all", "Several days", "More than half the days", "Nearly every day"],
        "questions": [
            "Little interest or pleasure in doing things",
            "Feeling down, depressed, or hopeless",
            "Trouble falling or staying asleep, or sleeping too much",
            "Feeling tired or having little energy",
            "Poor appetite or overeating",
            "Feeling bad about yourself — or that you are a failure or have let yourself or your family down",
            "Trouble concentrating on things, such as reading the newspaper or watching television",
            "Moving or speaking so slowly that other people could have noticed. Or the opposite — being so fidgety or restless that you have been moving around a lot more than usual",
            "Thoughts that you would be better off dead or of hurting yourself in some way",
        ],
        "bands": [(4, "minimal range"), (9, "mild range"), (14, "moderate range"),
                  (19, "moderately severe range"), (27, "severe range")],
    },
    "GAD7": {
        "name": "GAD-7",
        "intro": "Over the last 2 weeks, how often have you been bothered by the following problems?",
        "options": ["Not at all", "Several days", "More than half the days", "Nearly every day"],
        "questions": [
            "Feeling nervous, anxious or on edge",
            "Not being able to stop or control worrying",
            "Worrying too much about different things",
            "Trouble relaxing",
            "Being so restless that it is hard to sit still",
            "Becoming easily annoyed or irritable",
            "Feeling afraid as if something awful might happen",
        ],
        "bands": [(4, "minimal range"), (9, "mild range"), (14, "moderate range"),
                  (21, "severe range")],
    },
}

NON_DIAGNOSTIC_NOTE = (
    "This is a screening score, not a diagnosis. Only a qualified professional "
    "who talks with you can understand what it means for you. If these feelings "
    "are affecting your daily life, please consider discussing them with a "
    "psychologist or another trusted professional.")


def safety_guidance() -> dict:
    return {
        "message": ("You indicated thoughts of harming yourself. You deserve support "
                    "right now, and you do not have to face this alone."),
        "steps": [
            "If you might act on these thoughts, contact emergency services immediately.",
            "Tell a trusted person nearby — family, a friend, or a teacher you trust — and stay with someone.",
            "Consider booking a session with a psychologist on SkillBridge or another professional you trust.",
        ],
        "crisis_contacts": get_settings().crisis_contacts,
        "note": "This guidance is shown automatically and does not depend on any AI system.",
    }


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def psychologist_out(db: Session, p: PsychologistProfile) -> dict:
    return {"id": p.id, "user_id": p.user_id, "full_name": p.user.full_name,
            "specialization": p.specialization, "bio": p.bio,
            "qualifications": p.qualifications,
            "experience_years": p.experience_years, "languages": p.languages,
            "session_fee_pkr": p.session_fee_pkr,
            "verification_status": p.verification_status.value,
            "availability": [availability_out(a) for a in db.scalars(
                select(PsychologistAvailability).where(
                    PsychologistAvailability.psychologist_id == p.id)).all()]}


@router.get("/psychologists")
def list_psychologists(db: Session = Depends(get_db)):
    rows = db.scalars(select(PsychologistProfile).where(
        PsychologistProfile.verification_status == VerificationStatus.VERIFIED)).all()
    return {"items": [psychologist_out(db, p) for p in rows
                      if p.user.status.value == "ACTIVE"]}


@router.get("/psychologists/me")
def my_psychologist_profile(db: Session = Depends(get_db),
                            user: User = Depends(psych_only)):
    if user.psychologist_profile is None:
        raise HTTPException(404, "Psychologist profile not found")
    return psychologist_out(db, user.psychologist_profile)


@router.put("/psychologists/me")
def update_psychologist_profile(payload: PsychologistProfileIn,
                                db: Session = Depends(get_db),
                                user: User = Depends(psych_only)):
    profile = user.psychologist_profile
    if profile is None:
        profile = PsychologistProfile(user_id=user.id)
        db.add(profile); db.flush()
    for k, v in payload.model_dump(exclude_unset=True).items():
        if v is not None:  # explicit nulls are ignored, never written
            setattr(profile, k, v)
    db.commit(); db.refresh(profile)
    return psychologist_out(db, profile)


@router.post("/psychologists/me/availability", status_code=201)
def add_psychologist_availability(payload: AvailabilityIn, db: Session = Depends(get_db),
                                  user: User = Depends(psych_only)):
    profile = user.psychologist_profile
    if profile is None:
        raise HTTPException(404, "Psychologist profile not found")
    if payload.end_time <= payload.start_time:
        raise HTTPException(400, "end_time must be after start_time")
    row = PsychologistAvailability(psychologist_id=profile.id, **payload.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return availability_out(row)


@router.delete("/psychologists/me/availability/{availability_id}")
def delete_psychologist_availability(availability_id: str, db: Session = Depends(get_db),
                                     user: User = Depends(psych_only)):
    row = db.get(PsychologistAvailability, availability_id)
    if row is None or user.psychologist_profile is None \
            or row.psychologist_id != user.psychologist_profile.id:
        raise HTTPException(404, "Availability not found")
    db.delete(row); db.commit()
    return {"detail": "Availability removed"}


# ------------------------------------------------------------------ consent ---
@router.post("/consents", status_code=201)
def record_consent(payload: ConsentIn, db: Session = Depends(get_db),
                   user: User = Depends(student_only)):
    if payload.consent_type not in ("screening", "share_with_psychologist",
                                     "consultation_notes", "leaderboard"):
        raise HTTPException(400, "Unknown consent type")
    if payload.consent_type == "share_with_psychologist" \
            and not payload.psychologist_id:
        raise HTTPException(400, "psychologist_id is required for share consent")
    if payload.psychologist_id:
        psych = db.get(PsychologistProfile, payload.psychologist_id)
        if psych is None or psych.verification_status != VerificationStatus.VERIFIED \
                or psych.user.status.value != "ACTIVE":
            raise HTTPException(404, "Psychologist not available")
    record = ConsentRecord(student_id=user.id, **payload.model_dump())
    db.add(record); db.commit(); db.refresh(record)
    return {"id": record.id, "consent_type": record.consent_type,
            "granted": record.granted, "psychologist_id": record.psychologist_id}


@router.get("/consents/mine")
def my_consents(db: Session = Depends(get_db), user: User = Depends(student_only)):
    rows = db.scalars(select(ConsentRecord).where(
        ConsentRecord.student_id == user.id)
        .order_by(ConsentRecord.created_at.desc())).all()
    return {"items": [{"id": r.id, "consent_type": r.consent_type,
                       "granted": r.granted, "psychologist_id": r.psychologist_id,
                       "created_at": r.created_at.isoformat()} for r in rows]}


def _has_share_consent(db: Session, student_id: str, psychologist_profile_id: str) -> bool:
    latest = db.scalar(select(ConsentRecord).where(
        ConsentRecord.student_id == student_id,
        ConsentRecord.consent_type == "share_with_psychologist",
        ConsentRecord.psychologist_id == psychologist_profile_id)
        .order_by(ConsentRecord.created_at.desc()))
    return bool(latest and latest.granted)


# ---------------------------------------------------------------- screening ---
@router.get("/screening/instruments")
def screening_instruments():
    return {"instruments": [
        {"code": code, "name": spec["name"], "intro": spec["intro"],
         "options": spec["options"], "questions": spec["questions"],
         "voluntary": True, "note": NON_DIAGNOSTIC_NOTE}
        for code, spec in INSTRUMENTS.items()],
        "crisis_contacts": get_settings().crisis_contacts}


@router.post("/screening", status_code=201,
             dependencies=[Depends(rate_limit("screening", limit=20))])
def submit_screening(payload: ScreeningIn, db: Session = Depends(get_db),
                     user: User = Depends(student_only)):
    if not payload.consent:
        raise HTTPException(400, "Screening is voluntary and requires your explicit consent")
    spec = INSTRUMENTS[payload.instrument]
    if len(payload.answers) != len(spec["questions"]):
        raise HTTPException(400, f"{spec['name']} requires {len(spec['questions'])} answers")
    if any(a < 0 or a > 3 for a in payload.answers):
        raise HTTPException(400, "Each answer must be between 0 and 3")
    db.add(ConsentRecord(student_id=user.id, consent_type="screening", granted=True))
    total = sum(payload.answers)
    band = next(label for limit, label in spec["bands"] if total <= limit)
    # Deterministic safety rule, independent of any model: PHQ-9 item 9 > 0.
    self_harm_positive = payload.instrument == "PHQ9" and payload.answers[8] > 0
    result = ScreeningResult(student_id=user.id, instrument=payload.instrument,
                             answers_json=json.dumps(payload.answers),
                             total_score=total, score_band=band,
                             safety_guidance_shown=self_harm_positive)
    db.add(result); db.commit(); db.refresh(result)
    out = {"id": result.id, "instrument": payload.instrument, "total_score": total,
           "max_score": 3 * len(spec["questions"]), "score_band": band,
           "interpretation": NON_DIAGNOSTIC_NOTE,
           "created_at": result.created_at.isoformat()}
    if self_harm_positive:
        out["safety_guidance"] = safety_guidance()
    return out


def screening_out(r: ScreeningResult) -> dict:
    return {"id": r.id, "instrument": r.instrument, "total_score": r.total_score,
            "score_band": r.score_band, "answers": json.loads(r.answers_json),
            "safety_guidance_shown": r.safety_guidance_shown,
            "created_at": r.created_at.isoformat()}


@router.get("/screening/mine")
def my_screenings(db: Session = Depends(get_db), user: User = Depends(student_only)):
    rows = db.scalars(select(ScreeningResult).where(
        ScreeningResult.student_id == user.id)
        .order_by(ScreeningResult.created_at.desc())).all()
    return {"items": [screening_out(r) for r in rows], "note": NON_DIAGNOSTIC_NOTE}


@router.get("/screening/students/{student_id}")
def student_screenings_for_psychologist(student_id: str, db: Session = Depends(get_db),
                                        user: User = Depends(psych_only)):
    """A psychologist may view a student's screening history ONLY with that
    student's explicit, current share consent for this psychologist."""
    profile = user.psychologist_profile
    if profile is None \
            or profile.verification_status != VerificationStatus.VERIFIED \
            or not _has_share_consent(db, student_id, profile.id):
        raise HTTPException(403, "This student has not consented to share screening "
                                 "results with you")
    rows = db.scalars(select(ScreeningResult).where(
        ScreeningResult.student_id == student_id)
        .order_by(ScreeningResult.created_at.desc())).all()
    # No student id in the audit log: admins must not learn who
    # shared screenings with whom (counts-only admin model).
    audit(db, user, "wellbeing.screening_viewed_with_consent", "wellbeing")
    db.commit()
    return {"items": [screening_out(r) for r in rows], "note": NON_DIAGNOSTIC_NOTE}


# -------------------------------------------------------------- appointments ---
def appointment_out(db: Session, a: WellbeingAppointment) -> dict:
    psych = db.get(PsychologistProfile, a.psychologist_id)
    student = db.get(User, a.student_id)
    return {"id": a.id, "student_id": a.student_id,
            "student_name": student.full_name if student else None,
            "psychologist_id": a.psychologist_id,
            "psychologist_name": psych.user.full_name if psych else None,
            "starts_at": a.starts_at.isoformat(), "ends_at": a.ends_at.isoformat(),
            "reason": a.reason, "status": a.status.value,
            "created_at": a.created_at.isoformat()}


@router.post("/appointments", status_code=201,
             dependencies=[Depends(rate_limit("wellbeing-appointment", limit=30))])
def request_appointment(payload: AppointmentIn, db: Session = Depends(get_db),
                        user: User = Depends(student_only)):
    psych = db.get(PsychologistProfile, payload.psychologist_id)
    if psych is None or psych.verification_status != VerificationStatus.VERIFIED \
            or psych.user.status.value != "ACTIVE":
        raise HTTPException(404, "Psychologist not available")
    start = _aware(payload.starts_at)
    if start < datetime.now(timezone.utc):
        raise HTTPException(400, "Appointment must be in the future")
    end = start + timedelta(minutes=payload.duration_minutes)
    conflict = db.scalar(select(WellbeingAppointment).where(
        WellbeingAppointment.psychologist_id == psych.id,
        WellbeingAppointment.status.in_([RequestStatus.PENDING, RequestStatus.CONFIRMED]),
        WellbeingAppointment.starts_at < end, WellbeingAppointment.ends_at > start))
    if conflict:
        raise HTTPException(409, "That time overlaps another appointment for this psychologist")
    appointment = WellbeingAppointment(
        student_id=user.id, psychologist_id=psych.id, starts_at=start, ends_at=end,
        reason=payload.reason)
    db.add(appointment); db.flush()
    notify(db, psych.user_id, "wellbeing_appointment", "New appointment request",
           f"{user.full_name} requested a wellbeing appointment.", "/dashboard/psychologist")
    db.commit(); db.refresh(appointment)
    return appointment_out(db, appointment)


@router.get("/appointments/mine")
def my_appointments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == Role.STUDENT:
        rows = db.scalars(select(WellbeingAppointment).where(
            WellbeingAppointment.student_id == user.id)
            .order_by(WellbeingAppointment.starts_at.desc())).all()
    elif user.role == Role.PSYCHOLOGIST and user.psychologist_profile:
        rows = db.scalars(select(WellbeingAppointment).where(
            WellbeingAppointment.psychologist_id == user.psychologist_profile.id)
            .order_by(WellbeingAppointment.starts_at.desc())).all()
    else:
        # Teachers/admins never see wellbeing appointments.
        raise HTTPException(403, "Wellbeing appointments are private to the student "
                                 "and their psychologist")
    return {"items": [appointment_out(db, a) for a in rows]}


def _appointment_for(db: Session, appointment_id: str, user: User) -> WellbeingAppointment:
    a = db.get(WellbeingAppointment, appointment_id)
    if a is None:
        raise HTTPException(404, "Appointment not found")
    psych = db.get(PsychologistProfile, a.psychologist_id)
    if user.id not in (a.student_id, psych.user_id if psych else None):
        raise HTTPException(404, "Appointment not found")
    return a


@router.post("/appointments/{appointment_id}/decision")
def appointment_decision(appointment_id: str, payload: dict, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)):
    a = _appointment_for(db, appointment_id, user)
    psych = db.get(PsychologistProfile, a.psychologist_id)
    decision = str(payload.get("decision", ""))
    mapping = {"confirm": RequestStatus.CONFIRMED, "reject": RequestStatus.REJECTED,
               "cancel": RequestStatus.CANCELLED, "complete": RequestStatus.COMPLETED}
    if decision not in mapping:
        raise HTTPException(400, "decision must be confirm, reject, cancel or complete")
    if decision in ("confirm", "reject", "complete") and user.id != psych.user_id:
        raise HTTPException(403, "Only the psychologist can make this decision")
    allowed_from = {"confirm": [RequestStatus.PENDING], "reject": [RequestStatus.PENDING],
                    "cancel": [RequestStatus.PENDING, RequestStatus.CONFIRMED],
                    "complete": [RequestStatus.CONFIRMED]}[decision]
    if a.status not in allowed_from:
        raise HTTPException(409, f"Cannot {decision} an appointment in status {a.status.value}")
    now = datetime.now(timezone.utc)
    if decision == "confirm" and _aware(a.starts_at) < now:
        raise HTTPException(409, "Cannot confirm an appointment in the past")
    if decision == "complete" and _aware(a.starts_at) > now:
        raise HTTPException(409, "Cannot complete an appointment before it starts")
    a.status = mapping[decision]
    a.decided_at = datetime.now(timezone.utc)
    other = psych.user_id if user.id == a.student_id else a.student_id
    notify(db, other, "wellbeing_appointment_update",
           f"Appointment {a.status.value.lower()}",
           f"A wellbeing appointment was {a.status.value.lower()}.", "/wellbeing")
    db.commit()
    return appointment_out(db, a)


# --------------------------------------------------------- consultation notes ---
@router.post("/appointments/{appointment_id}/notes", status_code=201)
def add_consultation_note(appointment_id: str, payload: ConsultationNoteIn,
                          db: Session = Depends(get_db), user: User = Depends(psych_only)):
    a = _appointment_for(db, appointment_id, user)
    if a.status not in (RequestStatus.CONFIRMED, RequestStatus.COMPLETED):
        raise HTTPException(409, "Consultation notes require a confirmed or "
                                 "completed appointment")
    if payload.shared_with_student:
        latest = db.scalar(select(ConsentRecord).where(
            ConsentRecord.student_id == a.student_id,
            ConsentRecord.consent_type == "consultation_notes")
            .order_by(ConsentRecord.created_at.desc()))
        if latest is not None and not latest.granted:
            raise HTTPException(403, "This student has not consented to "
                                     "shared consultation notes")
    note = ConsultationNote(appointment_id=a.id, psychologist_user_id=user.id,
                            student_id=a.student_id, note=payload.note,
                            shared_with_student=payload.shared_with_student)
    db.add(note); db.commit(); db.refresh(note)
    return {"id": note.id, "shared_with_student": note.shared_with_student,
            "created_at": note.created_at.isoformat()}


@router.get("/appointments/{appointment_id}/notes")
def list_consultation_notes(appointment_id: str, db: Session = Depends(get_db),
                            user: User = Depends(get_current_user)):
    a = _appointment_for(db, appointment_id, user)
    rows = db.scalars(select(ConsultationNote).where(
        ConsultationNote.appointment_id == a.id)
        .order_by(ConsultationNote.created_at.desc())).all()
    if user.role == Role.PSYCHOLOGIST:
        visible = [n for n in rows if n.psychologist_user_id == user.id]
    elif user.role == Role.STUDENT:
        visible = [n for n in rows if n.shared_with_student]
    else:
        visible = []
    return {"items": [{"id": n.id, "note": n.note,
                       "shared_with_student": n.shared_with_student,
                       "created_at": n.created_at.isoformat()} for n in visible]}
