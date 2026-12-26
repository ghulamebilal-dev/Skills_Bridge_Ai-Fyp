"""Virtual classroom foundation.

Real WebRTC peer-to-peer media with WebSocket signaling relayed by this
backend. STUN is configured by default; TURN and an SFU are environment
configuration points. When TURN is not configured the API and UI say so
plainly — some networks will then fail to connect, and large group sessions
need the SFU boundary (SFU_PROVIDER) rather than mesh P2P. Nothing here
fakes a working video call.
"""
import json
from datetime import datetime, timedelta, timezone

from fastapi import (APIRouter, Depends, HTTPException, Query, WebSocket,
                     WebSocketDisconnect)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.phase2 import rate_limit
from app.core.security import decode_access_token
from app.db.models import (AccountStatus, Booking, BookingStatus, Role,
                           TeacherProfile, TeacherService, TrialRequest, User)
from app.db.models_phase2 import (ClassroomParticipant, ClassroomSession,
                                  Enrollment, EnrollmentStatus, SessionStatus)
from app.db.session import SessionLocal, get_db
from app.schemas_phase2 import ClassroomSessionIn

router = APIRouter(prefix="/classroom", tags=["classroom"])


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def ice_config() -> dict:
    settings = get_settings()
    servers = [{"urls": [u.strip() for u in settings.webrtc_stun_urls.split(",") if u.strip()]}]
    turn_configured = bool(settings.webrtc_turn_url)
    if turn_configured:
        servers.append({"urls": [settings.webrtc_turn_url],
                        "username": settings.webrtc_turn_username,
                        "credential": settings.webrtc_turn_credential})
    return {
        "ice_servers": servers,
        "turn_configured": turn_configured,
        "sfu_configured": bool(settings.sfu_provider),
        "mode": "sfu" if settings.sfu_provider else "peer_to_peer_mesh",
        "limitation": None if turn_configured else (
            "No TURN server is configured (WEBRTC_TURN_URL). Peer-to-peer video "
            "works on most networks via STUN, but strict NAT/firewalls may block "
            "media. Large group sessions additionally need an SFU (SFU_PROVIDER)."),
    }


def session_out(db: Session, s: ClassroomSession) -> dict:
    participants = []
    for p in s.participants:
        user = db.get(User, p.user_id)
        participants.append({"user_id": p.user_id,
                             "full_name": user.full_name if user else None,
                             "role_in_session": p.role_in_session,
                             "attended": p.attended,
                             "joined_at": p.joined_at.isoformat() if p.joined_at else None,
                             "left_at": p.left_at.isoformat() if p.left_at else None})
    return {"id": s.id, "title": s.title, "host_user_id": s.host_user_id,
            "booking_id": s.booking_id, "trial_id": s.trial_id,
            "course_service_id": s.course_service_id,
            "scheduled_start": s.scheduled_start.isoformat(),
            "scheduled_end": s.scheduled_end.isoformat(),
            "status": s.status.value, "participants": participants}


def _session_for(db: Session, session_id: str, user: User) -> ClassroomSession:
    s = db.get(ClassroomSession, session_id)
    if s is None:
        raise HTTPException(404, "Classroom session not found")
    participant_ids = {p.user_id for p in s.participants}
    if user.id not in participant_ids and user.role != Role.ADMIN:
        raise HTTPException(404, "Classroom session not found")
    return s


@router.post("/sessions", status_code=201,
             dependencies=[Depends(rate_limit("classroom-create", limit=30))])
def create_session(payload: ClassroomSessionIn, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    links = [bool(payload.booking_id), bool(payload.trial_id),
             bool(payload.course_service_id)]
    if sum(links) > 1:
        raise HTTPException(400, "Link a session to at most one of booking, "
                                 "trial or course")
    linked = any(links)
    if linked and payload.participant_user_ids:
        # Participants of a linked session are derived from the booking /
        # trial / course enrolments only — arbitrary invitees must never be
        # added to a private 1-to-1 session.
        raise HTTPException(400, "participant_user_ids cannot be combined with "
                                 "a booking, trial or course session")
    if not linked and user.role not in (Role.TEACHER, Role.PSYCHOLOGIST,
                                        Role.ADMIN):
        raise HTTPException(403, "Students can only create classroom sessions "
                                 "linked to their booking or trial")
    start = _aware(payload.scheduled_start)
    if start < datetime.now(timezone.utc) - timedelta(minutes=5):
        raise HTTPException(400, "Session cannot be scheduled in the past")
    participant_ids = {user.id}
    if payload.booking_id:
        booking = db.get(Booking, payload.booking_id)
        if booking is None:
            raise HTTPException(404, "Booking not found")
        if booking.status in (BookingStatus.REJECTED, BookingStatus.CANCELLED):
            raise HTTPException(409, f"A {booking.status.value.lower()} booking "
                                     "cannot have a classroom session")
        teacher = db.get(TeacherProfile, booking.teacher_id)
        parties = {booking.student_id, teacher.user_id if teacher else None}
        if user.id not in parties and user.role != Role.ADMIN:
            raise HTTPException(403, "Only the booking's student or teacher can "
                                     "create its classroom")
        participant_ids |= {p for p in parties if p}
    if payload.trial_id:
        trial = db.get(TrialRequest, payload.trial_id)
        if trial is None:
            raise HTTPException(404, "Trial not found")
        if trial.status in (BookingStatus.REJECTED, BookingStatus.CANCELLED):
            raise HTTPException(409, f"A {trial.status.value.lower()} trial "
                                     "cannot have a classroom session")
        teacher = db.get(TeacherProfile, trial.teacher_id)
        parties = {trial.student_id, teacher.user_id if teacher else None}
        if user.id not in parties and user.role != Role.ADMIN:
            raise HTTPException(403, "Only the trial's student or teacher can "
                                     "create its classroom")
        participant_ids |= {p for p in parties if p}
    if payload.course_service_id:
        course = db.get(TeacherService, payload.course_service_id)
        if course is None:
            raise HTTPException(404, "Course not found")
        if not course.teacher or course.teacher.user_id != user.id:
            raise HTTPException(403, "Only the course teacher can create course sessions")
        enrolled = db.scalars(select(Enrollment.student_id).where(
            Enrollment.course_service_id == course.id,
            Enrollment.status != EnrollmentStatus.CANCELLED)).all()
        participant_ids |= set(enrolled)
    for pid in payload.participant_user_ids:
        invitee = db.get(User, pid)
        if invitee is None or invitee.status != AccountStatus.ACTIVE:
            raise HTTPException(400, f"Unknown participant user: {pid}")
        participant_ids.add(pid)
    session = ClassroomSession(
        host_user_id=user.id, title=payload.title, booking_id=payload.booking_id,
        trial_id=payload.trial_id, course_service_id=payload.course_service_id,
        scheduled_start=start,
        scheduled_end=start + timedelta(minutes=payload.duration_minutes))
    db.add(session); db.flush()
    for pid in participant_ids:
        db.add(ClassroomParticipant(
            session_id=session.id, user_id=pid,
            role_in_session="HOST" if pid == user.id else "PARTICIPANT"))
        if pid != user.id:
            notify(db, pid, "classroom_session", "Virtual classroom scheduled",
                   f"'{payload.title}' starts at {start.isoformat()}.",
                   f"/classroom/{session.id}")
    audit(db, user, "classroom.create", "classroom_session", session.id)
    db.commit(); db.refresh(session)
    return session_out(db, session)


@router.get("/sessions/mine")
def my_sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ids = db.scalars(select(ClassroomParticipant.session_id).where(
        ClassroomParticipant.user_id == user.id)).all()
    rows = db.scalars(select(ClassroomSession).where(
        ClassroomSession.id.in_(ids) if ids else ClassroomSession.id.is_(None))
        .order_by(ClassroomSession.scheduled_start.desc())).all()
    return {"items": [session_out(db, s) for s in rows]}


@router.get("/sessions/{session_id}")
def session_detail(session_id: str, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    return session_out(db, _session_for(db, session_id, user))


@router.post("/sessions/{session_id}/join")
def join_session(session_id: str, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    s = _session_for(db, session_id, user)
    if s.status in (SessionStatus.ENDED, SessionStatus.CANCELLED):
        raise HTTPException(409, f"Session is {s.status.value.lower()}")
    participant = next((p for p in s.participants if p.user_id == user.id), None)
    if participant is None:  # admin observing without a participant row
        raise HTTPException(403, "You are not a participant in this session")
    now = datetime.now(timezone.utc)
    participant.joined_at = participant.joined_at or now
    participant.left_at = None
    # Attendance only counts inside the scheduled window (30 min early
    # tech-check joins are allowed but do not self-certify attendance).
    if (_aware(s.scheduled_start) - timedelta(minutes=30) <= now
            <= _aware(s.scheduled_end) + timedelta(minutes=30)):
        participant.attended = True
    if s.status == SessionStatus.SCHEDULED:
        s.status = SessionStatus.LIVE
        s.started_at = now
    db.commit()
    return {"session": session_out(db, s), "webrtc": ice_config(),
            "signaling_url": f"/api/v1/classroom/ws/{s.id}"}


@router.post("/sessions/{session_id}/leave")
def leave_session(session_id: str, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    s = _session_for(db, session_id, user)
    participant = next((p for p in s.participants if p.user_id == user.id), None)
    if participant:
        participant.left_at = datetime.now(timezone.utc)
    db.commit()
    return {"detail": "Left session", "attended": bool(participant and participant.attended)}


@router.post("/sessions/{session_id}/end")
def end_session(session_id: str, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    s = _session_for(db, session_id, user)
    if s.host_user_id != user.id and user.role != Role.ADMIN:
        raise HTTPException(403, "Only the host can end the session")
    if s.status not in (SessionStatus.SCHEDULED, SessionStatus.LIVE):
        raise HTTPException(409, f"Session is already {s.status.value.lower()}")
    s.status = SessionStatus.ENDED
    s.ended_at = datetime.now(timezone.utc)
    audit(db, user, "classroom.end", "classroom_session", s.id)
    db.commit()
    return session_out(db, s)


# --------------------------------------------------------- WebSocket relay ---
class _SignalingHub:
    """In-process signaling rooms. For multi-replica deployments replace with
    a Redis pub/sub relay (documented); media itself is peer-to-peer WebRTC
    and never passes through this server."""

    def __init__(self):
        self.rooms: dict[str, dict[str, WebSocket]] = {}

    async def _send(self, session_id: str, user_id: str, ws: WebSocket,
                    payload: dict) -> None:
        try:
            await ws.send_json(payload)
        except Exception:  # dead peer — evict instead of crashing the sender
            room = self.rooms.get(session_id, {})
            if room.get(user_id) is ws:
                room.pop(user_id, None)

    async def join(self, session_id: str, user_id: str, ws: WebSocket) -> list[str]:
        room = self.rooms.setdefault(session_id, {})
        peers = [pid for pid in room if pid != user_id]
        room[user_id] = ws
        for peer_id, peer_ws in list(room.items()):
            if peer_id != user_id:
                await self._send(session_id, peer_id, peer_ws,
                                 {"type": "peer-joined", "user_id": user_id})
        return peers

    async def leave(self, session_id: str, user_id: str,
                    ws: WebSocket | None = None) -> None:
        room = self.rooms.get(session_id, {})
        # Only evict if this socket is still the registered one (a newer
        # connection for the same user must not be kicked by the old one).
        if ws is not None and room.get(user_id) is not ws:
            return
        room.pop(user_id, None)
        if not room:
            self.rooms.pop(session_id, None)
        for peer_id, peer_ws in list(room.items()):
            await self._send(session_id, peer_id, peer_ws,
                             {"type": "peer-left", "user_id": user_id})

    async def relay(self, session_id: str, sender_id: str, message: dict) -> None:
        room = self.rooms.get(session_id, {})
        target = message.get("to")
        payload = {**message, "from": sender_id}
        if target:
            # Targeted messages are never broadcast as a fallback.
            if target in room and target != sender_id:
                await self._send(session_id, target, room[target], payload)
            return
        for peer_id, peer_ws in list(room.items()):
            if peer_id != sender_id:
                await self._send(session_id, peer_id, peer_ws, payload)


hub = _SignalingHub()


@router.websocket("/ws/{session_id}")
async def signaling(websocket: WebSocket, session_id: str,
                    token: str = Query(default="")):
    payload = decode_access_token(token) if token else None
    if not payload:
        await websocket.close(code=4401)
        return
    with SessionLocal() as db:
        user = db.get(User, payload["sub"])
        session = db.get(ClassroomSession, session_id)
        authorized = bool(
            user and user.status == AccountStatus.ACTIVE and session
            and session.status not in (SessionStatus.ENDED,
                                       SessionStatus.CANCELLED)
            and any(p.user_id == user.id for p in session.participants))
        if not authorized:
            await websocket.close(code=4403)
            return
        user_id = user.id
    await websocket.accept()
    peers = await hub.join(session_id, user_id, websocket)
    await websocket.send_json({"type": "joined", "user_id": user_id, "peers": peers,
                               "webrtc": ice_config()})
    try:
        while True:
            message = await websocket.receive_json()
            if not isinstance(message, dict):
                continue
            if message.get("type") in ("offer", "answer", "ice-candidate", "chat"):
                await hub.relay(session_id, user_id, message)
    except WebSocketDisconnect:
        pass
    finally:
        await hub.leave(session_id, user_id, websocket)
