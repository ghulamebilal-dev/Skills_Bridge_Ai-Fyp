"""Authentication & Identity module.

Production hardening:
- Real transactional email delivery (branded templates, retries, delivery log)
- Single-use expiring action tokens (verification / reset)
- Email one-time-code 2FA for privileged roles (hashed, attempt-limited)
- Rotating refresh sessions with metadata, listing and remote revocation
- IP + account throttles, hashed identifiers, no dev token leakage in prod
"""
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.config import dev_tokens_enabled, get_settings
from app.core.deps import get_current_user
from app.core.email import enqueue_email
from app.core.phase2 import client_ip, rate_limit
from app.core.security import (create_access_token, hash_password, hash_token,
                               new_opaque_token, verify_password)
from app.core.storage import IMAGE_TYPES, get_storage, validate_upload
from app.db.models import (AccountStatus, ActionToken, PsychologistProfile,
                           RefreshToken, ResearcherProfile, Role, StudentProfile,
                           TeacherProfile, User)
from app.db.session import get_db
from app.schemas import (ForgotPasswordIn, LoginIn, ProfileUpdateIn, RefreshIn,
                         RegisterIn, ResendVerificationIn, ResetPasswordIn,
                         StudentProfileIn, VerifyEmailIn)
from app.serializers import user_out

log = logging.getLogger("skillbridge.auth")
router = APIRouter(prefix="/auth", tags=["auth"])

PRIVILEGED_ROLES = ("TEACHER", "PSYCHOLOGIST", "RESEARCHER", "ADMIN")
OTP_MAX_ATTEMPTS = 5
OTP_TTL_MINUTES = 5


def _frontend_url(path: str) -> str:
    return f"{get_settings().frontend_url.rstrip('/')}{path}"


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _client_meta(request: Request | None) -> tuple[str | None, str | None]:
    if request is None:
        return None, None
    ua = (request.headers.get("user-agent") or "").strip()[:300] or None
    ip = client_ip(request)
    return ua, ip


def _send_mail(db: Session, user: User, template: str, context: dict[str, Any],
               dedupe_key: str | None = None) -> tuple[bool, bool]:
    """Queue a transactional email and persist its delivery row.

    Returns `(sent, queued)`. `sent` is true only for an idempotent duplicate
    already accepted by SMTP; `queued` means the background worker will deliver
    it (or fail honestly when SMTP is unconfigured, in which case the row is
    marked `failed` and neither flag is true). No tokens or bodies are stored
    in plaintext in the delivery ledger.
    """
    result = enqueue_email(db, to=user.email, template=template,
                           context=context, user_id=user.id,
                           dedupe_key=dedupe_key)
    return result.sent, result.queued


def _issue_tokens(db: Session, user: User, response: Response,
                  request: Request | None = None, *, alert: bool = False) -> dict:
    s = get_settings()
    access = create_access_token(user.id, user.role.value)
    refresh = new_opaque_token()
    ua, ip = _client_meta(request)
    db.add(RefreshToken(
        user_id=user.id, token_hash=hash_token(refresh),
        expires_at=datetime.now(timezone.utc) + timedelta(days=s.refresh_token_days),
        user_agent=ua, ip_address=ip, last_used_at=datetime.now(timezone.utc)))
    audit(db, user, "auth.session_created", "user", user.id)
    if alert:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        _send_mail(db, user, "login_alert", {
            "full_name": user.full_name, "login_time": now,
            "ip_address": ip, "login_url": _frontend_url("/login"),
        })
    db.commit()
    secure = s.environment == "production"
    response.set_cookie("access_token", access, httponly=True, samesite="lax",
                        secure=secure, max_age=s.access_token_minutes * 60)
    response.set_cookie("refresh_token", refresh, httponly=True, samesite="lax",
                        secure=secure, max_age=s.refresh_token_days * 86400)
    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer",
            "user": user_out(user)}


def _make_action_token(db: Session, user: User, purpose: str, hours: int) -> str:
    token = new_opaque_token()
    db.add(ActionToken(user_id=user.id, purpose=purpose,
                       token_hash=hash_token(token),
                       expires_at=datetime.now(timezone.utc) + timedelta(hours=hours)))
    return token


def _retire_action_tokens(db: Session, user_id: str, purpose: str) -> None:
    """Invalidate older unused tokens of the same purpose (single active link)."""
    now = datetime.now(timezone.utc)
    for old in db.scalars(select(ActionToken).where(
            ActionToken.user_id == user_id, ActionToken.purpose == purpose,
            ActionToken.used_at.is_(None))).all():
        old.used_at = now


def _dev_tokens_enabled() -> bool:
    # Production is always denied, even if the flag is mutated at runtime.
    return dev_tokens_enabled(get_settings())


@router.post("/register", status_code=201,
             dependencies=[Depends(rate_limit("auth-register-ip", limit=20,
                                               window_seconds=3600)),
                           Depends(rate_limit("auth-register-email", limit=10,
                                              window_seconds=3600,
                                              key_from_body="email"))])
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if payload.role == Role.ADMIN:
        raise HTTPException(403, "Admin accounts are provisioned by the platform, not self-registered")
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, password_hash=hash_password(payload.password),
                full_name=payload.full_name.strip(), role=payload.role)
    db.add(user); db.flush()
    if payload.role == Role.STUDENT:
        db.add(StudentProfile(user_id=user.id))
    elif payload.role == Role.TEACHER:
        db.add(TeacherProfile(user_id=user.id))
    elif payload.role == Role.PSYCHOLOGIST:
        db.add(PsychologistProfile(user_id=user.id))
    elif payload.role == Role.RESEARCHER:
        db.add(ResearcherProfile(user_id=user.id))
    verify_token = _make_action_token(db, user, "verify_email", 48)
    audit(db, user, "auth.register", "user", user.id, f"role={payload.role.value}")
    db.commit(); db.refresh(user)
    email_sent, email_queued = _send_mail(db, user, "verify_email", {
        "full_name": user.full_name,
        "verify_url": _frontend_url(f"/verify-email?token={verify_token}"),
    }, dedupe_key=f"verify:{hash_token(verify_token)}")
    db.commit()
    result: dict[str, Any] = {"user": user_out(user),
                              "verification_email_sent": email_sent,
                              "verification_email_queued": email_queued}
    if _dev_tokens_enabled():
        result["dev_email_verification_token"] = verify_token
    return result


@router.post("/login", dependencies=[
    Depends(rate_limit("auth-login", limit=8, window_seconds=900,
                       key_from_body="email")),
    Depends(rate_limit("auth-login-ip", limit=40, window_seconds=900)),
])
def login(payload: LoginIn, response: Response, request: Request,
          db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    if user.status != AccountStatus.ACTIVE:
        raise HTTPException(403, f"Account is {user.status.value.lower()}. Contact support.")
    if not user.email_verified:
        raise HTTPException(403, "Please verify your email before logging in")
    audit(db, user, "auth.login", "user", user.id); db.commit()
    # Blueprint 10.2: 2FA required for teacher/mentor/psychologist/admin.
    s = get_settings()
    if user.role.value in PRIVILEGED_ROLES and s.require_2fa_privileged:
        code = f"{secrets.randbelow(1000000):06d}"
        challenge = str(uuid.uuid4())
        db.add(ActionToken(
            user_id=user.id, purpose=f"2fa:{challenge}",
            token_hash=hash_token(code + challenge),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=OTP_TTL_MINUTES),
            attempts=0))
        sent, queued = _send_mail(db, user, "otp_code", {
            "full_name": user.full_name, "code": code,
            "expires_minutes": OTP_TTL_MINUTES,
        }, dedupe_key=f"2fa:{challenge}")
        db.commit()
        if not (sent or queued) and not _dev_tokens_enabled():
            raise HTTPException(
                503, "Could not send the one-time sign-in code. Please try again shortly.")
        out: dict[str, Any] = {
            "requires_2fa": True, "challenge_token": challenge,
            "detail": "Enter the one-time code sent to your email.",
        }
        if _dev_tokens_enabled():
            out["dev_2fa_code"] = code
        return out
    return _issue_tokens(db, user, response, request, alert=True)


@router.post("/2fa/verify", dependencies=[Depends(rate_limit(
    "auth-2fa", limit=5, window_seconds=300,
    key_from_body="challenge_token"))])
def verify_2fa(payload: dict, response: Response, request: Request,
               db: Session = Depends(get_db)):
    challenge = str(payload.get("challenge_token", "") or "").strip()
    code = str(payload.get("code", "") or "").strip()
    if not challenge or len(code) != 6 or not code.isdigit():
        raise HTTPException(401, "Invalid or expired one-time code")
    row = db.scalar(select(ActionToken).where(
        ActionToken.purpose == f"2fa:{challenge}"))
    now = datetime.now(timezone.utc)
    if row is None or row.used_at is not None or _aware(row.expires_at) < now:
        raise HTTPException(401, "Invalid or expired one-time code")
    if (row.attempts or 0) >= OTP_MAX_ATTEMPTS:
        row.used_at = now; db.commit()
        raise HTTPException(429, "Too many incorrect codes. Request a new sign-in code.")
    if not secrets.compare_digest(row.token_hash, hash_token(code + challenge)):
        row.attempts = (row.attempts or 0) + 1
        if row.attempts >= OTP_MAX_ATTEMPTS:
            row.used_at = now
        db.commit()
        raise HTTPException(401, "Invalid or expired one-time code")
    row.used_at = now
    user = db.get(User, row.user_id)
    if user is None or user.status != AccountStatus.ACTIVE:
        db.commit()
        raise HTTPException(403, "Account is not active")
    audit(db, user, "auth.2fa_verified", "user", user.id)
    return _issue_tokens(db, user, response, request, alert=True)


@router.post("/refresh", dependencies=[Depends(rate_limit(
    "auth-refresh", limit=30, window_seconds=60))])
def refresh(payload: RefreshIn, response: Response, request: Request,
            db: Session = Depends(get_db)):
    row = db.scalar(select(RefreshToken).where(
        RefreshToken.token_hash == hash_token(payload.refresh_token)))
    now = datetime.now(timezone.utc)
    if row is None or _aware(row.expires_at) < now:
        raise HTTPException(401, "Refresh token is invalid or expired")
    if row.revoked_at is not None:
        # Replay of a rotated/revoked token: assume theft, revoke this
        # account's other active sessions too.
        for other in db.scalars(select(RefreshToken).where(
                RefreshToken.user_id == row.user_id,
                RefreshToken.revoked_at.is_(None))).all():
            other.revoked_at = now
        audit(db, None, "auth.refresh_replay_detected", "user", row.user_id)
        db.commit()
        raise HTTPException(401, "Refresh token is invalid or expired")
    user = db.get(User, row.user_id)
    if user is None or user.status != AccountStatus.ACTIVE:
        raise HTTPException(403, "Account is not active")
    if not user.email_verified:
        raise HTTPException(403, "Please verify your email before refreshing the session")
    row.revoked_at = now  # rotation: old token can never be reused
    row.last_used_at = now
    return _issue_tokens(db, user, response, request)


@router.post("/logout")
def logout(payload: RefreshIn, response: Response, db: Session = Depends(get_db),
           user: User = Depends(get_current_user)):
    row = db.scalar(select(RefreshToken).where(
        RefreshToken.token_hash == hash_token(payload.refresh_token),
        RefreshToken.user_id == user.id))
    if row and row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        audit(db, user, "auth.logout", "user", user.id)
        db.commit()
    response.delete_cookie("access_token"); response.delete_cookie("refresh_token")
    return {"detail": "Logged out"}


def _session_out(row: RefreshToken, current_hash: str | None) -> dict:
    return {
        "id": row.id, "user_agent": row.user_agent, "ip_address": row.ip_address,
        "created_at": row.created_at.isoformat(),
        "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
        "expires_at": row.expires_at.isoformat(),
        "current": bool(current_hash and row.token_hash == current_hash),
    }


@router.get("/sessions")
def list_sessions(request: Request, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    refresh_cookie = request.cookies.get("refresh_token")
    current_hash = hash_token(refresh_cookie) if refresh_cookie else None
    rows = db.scalars(select(RefreshToken).where(
        RefreshToken.user_id == user.id,
        RefreshToken.revoked_at.is_(None),
        RefreshToken.expires_at > now).order_by(
        RefreshToken.created_at.desc())).all()
    return {"items": [_session_out(r, current_hash) for r in rows]}


@router.delete("/sessions/{session_id}")
def revoke_session(session_id: str, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    row = db.get(RefreshToken, session_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "Session not found")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        audit(db, user, "auth.session_revoked", "refresh_token", row.id)
        db.commit()
    return {"detail": "Session revoked"}


@router.post("/sessions/revoke-all")
def revoke_all_sessions(request: Request, response: Response,
                        keep_current: bool = Query(False),
                        db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    keep_hash = None
    if keep_current:
        cookie = request.cookies.get("refresh_token")
        keep_hash = hash_token(cookie) if cookie else None
    revoked = 0
    for row in db.scalars(select(RefreshToken).where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None))).all():
        if keep_hash and row.token_hash == keep_hash:
            continue
        row.revoked_at = now
        revoked += 1
    audit(db, user, "auth.sessions_revoked_all", "user", user.id,
          f"count={revoked}; keep_current={keep_current}")
    db.commit()
    if not keep_current:
        response.delete_cookie("access_token"); response.delete_cookie("refresh_token")
    return {"detail": "Sessions revoked", "revoked": revoked}


@router.post("/forgot-password", dependencies=[
    Depends(rate_limit("auth-forgot", limit=5, window_seconds=3600,
                       key_from_body="email")),
    Depends(rate_limit("auth-forgot-ip", limit=15, window_seconds=3600)),
])
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    result: dict[str, Any] = {
        "detail": "If an account exists for that email, a reset link has been sent."}
    if user:
        _retire_action_tokens(db, user.id, "reset_password")
        token = _make_action_token(db, user, "reset_password", 2)
        audit(db, user, "auth.password_reset_requested", "user", user.id)
        db.commit()
        sent, queued = _send_mail(db, user, "password_reset", {
            "full_name": user.full_name,
            "reset_url": _frontend_url(f"/reset-password?token={token}"),
        }, dedupe_key=f"reset:{hash_token(token)}")
        db.commit()
        result["email_sent"] = sent
        result["email_queued"] = queued
        if _dev_tokens_enabled():
            result["dev_reset_token"] = token
    return result


@router.post("/reset-password", dependencies=[
    Depends(rate_limit("auth-reset", limit=5, window_seconds=900,
                       key_from_body="token")),
    Depends(rate_limit("auth-reset-ip", limit=15, window_seconds=900)),
])
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    row = _consume_action_token(db, payload.token, "reset_password")
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(400, "Token is invalid or expired")
    user.password_hash = hash_password(payload.new_password)
    now = datetime.now(timezone.utc)
    for rt in db.scalars(select(RefreshToken).where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None))).all():
        rt.revoked_at = now
    audit(db, user, "auth.password_reset", "user", user.id)
    notify(db, user.id, "security", "Your password was changed",
           "Your SkillBridge AI password was reset and all active sessions "
           "were signed out. If this wasn't you, contact support immediately.",
           "/settings")
    db.commit()
    return {"detail": "Password updated. Please log in again."}


@router.post("/verify-email", dependencies=[Depends(rate_limit(
    "auth-verify-email", limit=5, window_seconds=900,
    key_from_body="token"))])
def verify_email(payload: VerifyEmailIn, db: Session = Depends(get_db)):
    row = _consume_action_token(db, payload.token, "verify_email")
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(400, "Token is invalid or expired")
    first_verification = not user.email_verified
    user.email_verified = True
    audit(db, user, "auth.email_verified", "user", user.id)
    db.flush()
    if first_verification:
        _send_mail(db, user, "welcome", {
            "full_name": user.full_name,
            "role_label": user.role.value.replace("_", " ").title(),
            "login_url": _frontend_url("/login"),
        }, dedupe_key=f"welcome:{user.id}")
    db.commit()
    return {"detail": "Email verified"}


@router.post("/resend-verification", dependencies=[
    Depends(rate_limit("auth-resend-verification", limit=3, window_seconds=3600,
                       key_from_body="email")),
    Depends(rate_limit("auth-resend-ip", limit=10, window_seconds=3600)),
])
def resend_verification(payload: ResendVerificationIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    result: dict[str, Any] = {
        "detail": "If the account exists and is not verified, a verification email has been sent.",
        "email_sent": False}
    if user is None or user.email_verified:
        return result
    _retire_action_tokens(db, user.id, "verify_email")
    token = _make_action_token(db, user, "verify_email", 48)
    db.commit()
    email_sent, email_queued = _send_mail(db, user, "verify_email", {
        "full_name": user.full_name,
        "verify_url": _frontend_url(f"/verify-email?token={token}"),
    }, dedupe_key=f"verify:{hash_token(token)}")
    db.commit()
    result["email_sent"] = email_sent
    result["email_queued"] = email_queued
    if _dev_tokens_enabled():
        result["dev_email_verification_token"] = token
    return result


def _consume_action_token(db: Session, token: str, purpose: str) -> ActionToken:
    row = db.scalar(select(ActionToken).where(
        ActionToken.token_hash == hash_token(token),
        ActionToken.purpose == purpose))
    now = datetime.now(timezone.utc)
    if row is None or row.used_at is not None or _aware(row.expires_at) < now:
        raise HTTPException(400, "Token is invalid or expired")
    # Atomic single-use guard: only one request can consume this token.
    result = db.execute(update(ActionToken).where(
        ActionToken.id == row.id, ActionToken.used_at.is_(None)
    ).values(used_at=now))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(400, "Token is invalid or expired")
    row.used_at = now
    return row


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    data = user_out(user)
    if user.student_profile:
        p = user.student_profile
        import json as _json
        data["student_profile"] = {
            "academic_level": p.academic_level, "institution": p.institution,
            "goals": p.goals,
            "subjects_interests": _json.loads(p.subjects_interests or "[]"),
            "preferred_language": p.preferred_language,
            "budget_min_pkr": p.budget_min_pkr, "budget_max_pkr": p.budget_max_pkr,
            "weekly_availability": _json.loads(p.weekly_availability or "[]"),
            "leaderboard_opt_in": p.leaderboard_opt_in, "calm_mode": p.calm_mode}
    if user.teacher_profile:
        data["teacher_profile_id"] = user.teacher_profile.id
        data["verification_status"] = user.teacher_profile.verification_status.value
    if user.psychologist_profile:
        p = user.psychologist_profile
        data["verification_status"] = p.verification_status.value
        data["psychologist_profile"] = {
            "specialization": p.specialization, "bio": p.bio,
            "license_number": p.license_number, "experience_years": p.experience_years,
            "languages": p.languages, "session_fee_pkr": p.session_fee_pkr,
            "verification_status": p.verification_status.value}
    if user.researcher_profile:
        import json as _json
        p = user.researcher_profile
        data["verification_status"] = p.verification_status.value
        data["researcher_profile"] = {
            "id": p.id, "headline": p.headline, "bio": p.bio,
            "institution": p.institution,
            "research_interests": _json.loads(p.research_interests or "[]"),
            "expertise": p.expertise, "languages": p.languages,
            "experience_years": p.experience_years,
            "verification_status": p.verification_status.value}
    return data


@router.patch("/me")
def update_me(payload: ProfileUpdateIn, db: Session = Depends(get_db),
              user: User = Depends(get_current_user)):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    audit(db, user, "auth.profile_update", "user", user.id)
    db.commit(); db.refresh(user)
    return user_out(user)


@router.put("/me/student-profile")
def update_student_profile(payload: StudentProfileIn, db: Session = Depends(get_db),
                           user: User = Depends(get_current_user)):
    if user.role != Role.STUDENT:
        raise HTTPException(403, "Only students have a student profile")
    profile = user.student_profile or StudentProfile(user_id=user.id)
    db.add(profile)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, field, value)
    db.commit()
    return {"academic_level": profile.academic_level, "institution": profile.institution,
            "goals": profile.goals}


@router.post("/me/avatar")
async def upload_avatar(file: UploadFile, db: Session = Depends(get_db),
                        user: User = Depends(get_current_user)):
    data, ext = await validate_upload(file, IMAGE_TYPES)
    storage = get_storage()
    if user.avatar_key:
        storage.delete("public", user.avatar_key)
    user.avatar_key = storage.save("public", data, ext)
    db.commit()
    return {"avatar_url": f"/api/v1/files/public/{user.avatar_key}"}
