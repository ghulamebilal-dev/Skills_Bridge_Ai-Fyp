"""Payments: legacy labelled sandbox flow PLUS real provider checkout
(Stripe hosted Checkout, Easypaisa/JazzCash hosted forms) per Blueprint v2
§11.3 with the user override of sandbox-only R-15. Real providers run in
TEST mode by default; live money requires PAYMENTS_LIVE_ENABLED=true and
the operator's own live keys in .env (see app.core.config). No card data
is accepted or stored; confirmation arrives by signed webhook/callback
and only then does enrollment/booking payment state change."""
import hashlib
import json
import logging
import uuid
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import audit, notify
from app.core.config import get_settings
from app.core.deps import get_current_user, require_roles
from app.core.email import enqueue_email
from app.core.phase2 import award_xp, log_activity, rate_limit
from app.db.models import (Booking, BookingStatus, ListingStatus, Role,
                           ServiceKind, TeacherProfile, TeacherService, User,
                           VerificationStatus)
from app.db.models_phase2 import (Enrollment, EnrollmentStatus, PaymentStatus,
                                  PaymentTransaction)
from app.db.models_prod import WebhookEvent
from app.db.session import get_db
from app.modules.payments.providers import (PaymentNotConfigured,
                                            PaymentProviderError,
                                            get_payment_provider,
                                            minor_to_pkr)
from app.modules.payments.stripe_provider import verify_stripe_signature
from app.modules.payments.wallets import verify_callback_signature
from app.schemas_phase2 import CheckoutIn, RefundIn, SandboxPayIn

router = APIRouter(prefix="/payments", tags=["payments"])
student_only = require_roles(Role.STUDENT)
log = logging.getLogger("skillbridge.payments")


def _provider_label(txn: PaymentTransaction) -> str:
    if txn.provider == "sandbox":
        return "Sandbox simulation"
    if txn.provider == "free":
        return "Free enrollment"
    return f"{txn.provider} ({'test mode' if txn.is_sandbox else 'live'})"


def _send_payment_receipt(db: Session, txn: PaymentTransaction) -> None:
    """Email a branded receipt (idempotent per transaction; best-effort)."""
    if txn.amount_pkr <= 0:
        return
    try:
        payer = db.get(User, txn.payer_id)
        if payer is None or not payer.email:
            return
        enqueue_email(
            db, to=payer.email, template="payment_receipt", user_id=payer.id,
            dedupe_key=f"receipt:{txn.id}",
            context={"full_name": payer.full_name,
                     "amount_pkr": txn.amount_pkr,
                     "description": txn.description or "SkillBridge AI purchase",
                     "transaction_id": txn.id, "provider": txn.provider,
                     "provider_label": _provider_label(txn),
                     "status": txn.status.value,
                     "history_url": f"{get_settings().frontend_url.rstrip('/')}/settings"})
    except Exception:  # receipt failures must never undo a confirmed payment
        log.warning("Payment receipt email failed for transaction=%s", txn.id)


@router.get("/config")
def checkout_config():
    """Expose non-secret checkout mode so the UI never mistakes sandbox for Stripe."""
    settings = get_settings()
    provider = settings.payment_provider
    configured = False
    if provider != "sandbox":
        try:
            configured = get_payment_provider(provider, settings).configured
        except PaymentNotConfigured:
            configured = False
    return {"sandbox_enabled": settings.payment_sandbox_enabled,
            "provider": provider,
            "provider_configured": configured,
            "mode": settings.payments_mode}


# A booking/course counts as paid while money is held, including after a
# partial refund — otherwise a second full checkout could double-charge.
PAID_STATUSES = (PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED)


def _already_paid(db: Session, payer_id: str, booking_id: str | None,
                  course_service_id: str | None,
                  exclude_txn_id: str | None = None) -> bool:
    stmt = select(PaymentTransaction.id).where(
        PaymentTransaction.status.in_(PAID_STATUSES))
    if booking_id:
        stmt = stmt.where(PaymentTransaction.booking_id == booking_id)
    else:
        stmt = stmt.where(
            PaymentTransaction.course_service_id == course_service_id,
            PaymentTransaction.payer_id == payer_id)
    if exclude_txn_id:
        stmt = stmt.where(PaymentTransaction.id != exclude_txn_id)
    return db.scalar(stmt) is not None


def txn_out(t: PaymentTransaction) -> dict:
    return {"id": t.id, "payer_id": t.payer_id, "booking_id": t.booking_id,
            "course_service_id": t.course_service_id, "amount_pkr": t.amount_pkr,
            "refunded_pkr": t.refunded_pkr, "status": t.status.value,
            "is_sandbox": t.is_sandbox, "provider": t.provider,
            "provider_reference": t.provider_reference,
            "description": t.description, "created_at": t.created_at.isoformat(),
            "mode": ("sandbox" if t.provider == "sandbox"
                     else "live" if not t.is_sandbox else "test"),
            "sandbox_label": (
                "SANDBOX — simulated transaction, no real payment"
                if t.provider == "sandbox" else
                "LIVE payment" if not t.is_sandbox else
                "TEST MODE — provider test transaction, no real money")}


@router.post("/checkout", status_code=201,
             dependencies=[Depends(rate_limit("payment-checkout", limit=30))])
def checkout(payload: CheckoutIn, db: Session = Depends(get_db),
             user: User = Depends(student_only)):
    if not get_settings().payment_sandbox_enabled:
        raise HTTPException(503, "Sandbox payments are disabled")
    if bool(payload.booking_id) == bool(payload.course_service_id):
        raise HTTPException(400, "Provide exactly one of booking_id or course_service_id")
    if payload.booking_id:
        booking = db.get(Booking, payload.booking_id)
        if booking is None or booking.student_id != user.id:
            raise HTTPException(404, "Booking not found")
        if booking.status in (BookingStatus.REJECTED, BookingStatus.CANCELLED):
            raise HTTPException(409, f"A {booking.status.value.lower()} booking "
                                     "cannot be paid for")
        amount, teacher_id = booking.price_pkr_snapshot, booking.teacher_id
        description = f"Sandbox payment for booking {booking.id}"
        if _already_paid(db, user.id, booking.id, None):
            raise HTTPException(409, "This booking already has a successful sandbox payment")
    else:
        course = db.get(TeacherService, payload.course_service_id)
        if course is None or course.kind != ServiceKind.COURSE:
            raise HTTPException(404, "Course not found")
        enrolled = db.scalar(select(Enrollment).where(
            Enrollment.student_id == user.id,
            Enrollment.course_service_id == course.id,
            Enrollment.status != EnrollmentStatus.CANCELLED))
        publicly_payable = (
            course.status == ListingStatus.APPROVED and course.teacher
            and course.teacher.verification_status == VerificationStatus.VERIFIED
            and course.teacher.user.status.value == "ACTIVE")
        if not publicly_payable and not enrolled:
            raise HTTPException(404, "Course is not available for payment")
        if _already_paid(db, user.id, None, course.id):
            raise HTTPException(409, "You have already paid for this course (sandbox)")
        amount, teacher_id = course.price_pkr, course.teacher_id
        description = f"Sandbox payment for course '{course.title}'"
    txn = PaymentTransaction(
        payer_id=user.id, payee_teacher_id=teacher_id,
        booking_id=payload.booking_id, course_service_id=payload.course_service_id,
        amount_pkr=amount, provider_reference=f"sandbox_{uuid.uuid4().hex[:24]}",
        description=description, is_sandbox=True, provider="sandbox")
    db.add(txn); db.commit(); db.refresh(txn)
    return txn_out(txn)


@router.post("/{transaction_id}/sandbox-pay")
def sandbox_pay(transaction_id: str, payload: SandboxPayIn,
                db: Session = Depends(get_db), user: User = Depends(student_only)):
    if not get_settings().payment_sandbox_enabled:
        raise HTTPException(503, "Sandbox payments are disabled")
    txn = db.get(PaymentTransaction, transaction_id)
    if txn is None or txn.payer_id != user.id:
        raise HTTPException(404, "Transaction not found")
    if txn.status != PaymentStatus.PENDING:
        raise HTTPException(409, f"Transaction is already {txn.status.value}")
    if payload.outcome == "success" and _already_paid(
            db, user.id, txn.booking_id, txn.course_service_id,
            exclude_txn_id=txn.id):
        # Another pending checkout for the same booking/course was paid
        # first — settling this one too would double-charge.
        raise HTTPException(409, "This booking/course already has a successful "
                                 "sandbox payment")
    txn.status = PaymentStatus.SUCCEEDED if payload.outcome == "success" \
        else PaymentStatus.FAILED
    if txn.status == PaymentStatus.SUCCEEDED and txn.course_service_id:
        enrollment = db.scalar(select(Enrollment).where(
            Enrollment.student_id == user.id,
            Enrollment.course_service_id == txn.course_service_id))
        if enrollment is None:
            enrollment = Enrollment(student_id=user.id,
                                    course_service_id=txn.course_service_id,
                                    status=EnrollmentStatus.ACTIVE)
            db.add(enrollment); db.flush()
        elif enrollment.status in (EnrollmentStatus.PENDING_PAYMENT,
                                   EnrollmentStatus.CANCELLED):
            enrollment.status = EnrollmentStatus.ACTIVE
            enrollment.completed_at = None
        course = db.get(TeacherService, txn.course_service_id)
        award_xp(db, user.id, "course_enroll", f"enroll:{enrollment.id}",
                 course.title if course else "Course")
        log_activity(db, user.id, "course_enrolled", "course", txn.course_service_id)
        notify(db, user.id, "course_enrollment", "Enrollment confirmed",
               f"You are enrolled in '{course.title if course else 'your course'}'.",
               f"/courses/{txn.course_service_id}", template="enrollment",
               context={"course_title": course.title if course else "your course",
                        "course_url": f"/courses/{txn.course_service_id}"})
        _send_payment_receipt(db, txn)
    if txn.status == PaymentStatus.SUCCEEDED and txn.payee_teacher_id:
        teacher = db.get(TeacherProfile, txn.payee_teacher_id)
        if teacher:
            notify(db, teacher.user_id, "payment", "Sandbox payment received",
                   f"A simulated payment of PKR {txn.amount_pkr:,} was recorded.",
                   "/dashboard/teacher", template="payment_receipt",
                   context={"amount_pkr": txn.amount_pkr,
                            "description": txn.description or "Sandbox payment",
                            "transaction_id": txn.id, "provider": txn.provider,
                            "provider_label": _provider_label(txn),
                            "status": txn.status.value,
                            "history_url": f"{get_settings().frontend_url.rstrip('/')}/expert/earnings"})
    audit(db, user, f"payment.sandbox_{payload.outcome}", "payment", txn.id)
    db.commit(); db.refresh(txn)
    return txn_out(txn)


@router.post("/{transaction_id}/refund")
def refund(transaction_id: str, payload: RefundIn, db: Session = Depends(get_db),
           user: User = Depends(get_current_user)):
    txn = db.get(PaymentTransaction, transaction_id)
    if txn is None or (txn.payer_id != user.id and user.role != Role.ADMIN):
        raise HTTPException(404, "Transaction not found")
    if txn.status not in (PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED):
        raise HTTPException(409, "Only successful sandbox payments can be refunded")
    remaining = txn.amount_pkr - txn.refunded_pkr
    if remaining <= 0:
        raise HTTPException(409, "Nothing left to refund on this transaction")
    amount = payload.amount_pkr or remaining
    if amount > remaining:
        raise HTTPException(400, "Refund exceeds the remaining paid amount")
    # Conditional update so two concurrent refunds cannot over-refund.
    result = db.execute(
        update(PaymentTransaction)
        .where(PaymentTransaction.id == txn.id,
               PaymentTransaction.refunded_pkr + amount
               <= PaymentTransaction.amount_pkr)
        .values(refunded_pkr=PaymentTransaction.refunded_pkr + amount))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Refund exceeds the remaining paid amount")
    db.refresh(txn)
    txn.status = PaymentStatus.REFUNDED if txn.refunded_pkr >= txn.amount_pkr \
        else PaymentStatus.PARTIALLY_REFUNDED
    if txn.status == PaymentStatus.REFUNDED and txn.course_service_id:
        enrollment = db.scalar(select(Enrollment).where(
            Enrollment.student_id == txn.payer_id,
            Enrollment.course_service_id == txn.course_service_id))
        if enrollment and enrollment.status in (EnrollmentStatus.ACTIVE,
                                                EnrollmentStatus.COMPLETED):
            enrollment.status = EnrollmentStatus.PENDING_PAYMENT
    audit(db, user, "payment.sandbox_refund", "payment", txn.id, f"PKR {amount}")
    notify(db, txn.payer_id, "payment_refund", "Sandbox refund recorded",
           f"A simulated refund of PKR {amount:,} was recorded.", "/dashboard/student",
           template="payment_refund",
           context={"amount_pkr": amount,
                    "description": txn.description or "your purchase"})
    if txn.payee_teacher_id:
        teacher = db.get(TeacherProfile, txn.payee_teacher_id)
        if teacher:
            notify(db, teacher.user_id, "payment_refund", "Sandbox refund recorded",
                   f"A simulated refund of PKR {amount:,} was recorded against "
                   "one of your payments.", "/dashboard/teacher",
                   template="payment_refund",
                   context={"amount_pkr": amount,
                            "description": txn.description or "a payment"})
    db.commit(); db.refresh(txn)
    return txn_out(txn)


@router.get("/mine")
def my_transactions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == Role.STUDENT:
        rows = db.scalars(select(PaymentTransaction).where(
            PaymentTransaction.payer_id == user.id)
            .order_by(PaymentTransaction.created_at.desc())).all()
    elif user.role == Role.TEACHER and user.teacher_profile:
        rows = db.scalars(select(PaymentTransaction).where(
            PaymentTransaction.payee_teacher_id == user.teacher_profile.id)
            .order_by(PaymentTransaction.created_at.desc())).all()
    else:
        raise HTTPException(403, "No transaction history for this role")
    return {"items": [txn_out(t) for t in rows],
            "sandbox_label": "All transactions are sandbox simulations."}


# ------------------------------------------------------- real providers ---
# State machine: PENDING --webhook success--> SUCCEEDED --refund-->
# PARTIALLY_REFUNDED --> REFUNDED; PENDING --webhook failure/expiry-->
# FAILED. Enrollment activates only on SUCCEEDED (never on checkout
# creation) and returns to PENDING_PAYMENT on full refund. Webhook replay
# is idempotent: an already-settled transaction is acknowledged, not
# re-settled, so enrollment/XP/notifications fire exactly once.

class CheckoutSessionIn(BaseModel):
    provider: str = Field(default="stripe",
                          pattern="^(stripe|easypaisa|jazzcash)$")
    booking_id: str | None = None
    course_service_id: str | None = None
    success_url: str | None = None
    cancel_url: str | None = None


class ProviderRefundIn(BaseModel):
    transaction_id: str
    amount_pkr: int | None = Field(default=None, ge=1)


def _resolve_purchase(db, user, booking_id, course_service_id):
    """Server-side amount/teacher for a booking or course (never client)."""
    if bool(booking_id) == bool(course_service_id):
        raise HTTPException(400, "Provide exactly one of booking_id or course_service_id")
    if booking_id:
        booking = db.get(Booking, booking_id)
        if booking is None or booking.student_id != user.id:
            raise HTTPException(404, "Booking not found")
        if booking.status in (BookingStatus.REJECTED, BookingStatus.CANCELLED):
            raise HTTPException(409, f"A {booking.status.value.lower()} booking "
                                     "cannot be paid for")
        if _already_paid(db, user.id, booking.id, None):
            raise HTTPException(409, "This booking already has a successful payment")
        return booking.price_pkr_snapshot, booking.teacher_id, \
            f"Payment for booking {booking.id}"
    course = db.get(TeacherService, course_service_id)
    if course is None or course.kind != ServiceKind.COURSE:
        raise HTTPException(404, "Course not found")
    enrolled = db.scalar(select(Enrollment).where(
        Enrollment.student_id == user.id,
        Enrollment.course_service_id == course.id,
        Enrollment.status != EnrollmentStatus.CANCELLED))
    publicly_payable = (
        course.status == ListingStatus.APPROVED and course.teacher
        and course.teacher.verification_status == VerificationStatus.VERIFIED
        and course.teacher.user.status.value == "ACTIVE")
    if not publicly_payable and not enrolled:
        raise HTTPException(404, "Course is not available for payment")
    if _already_paid(db, user.id, None, course.id):
        raise HTTPException(409, "You have already paid for this course")
    return course.price_pkr, course.teacher_id, f"Payment for course '{course.title}'"


def _settle_success(db, txn: PaymentTransaction) -> bool:
    """PENDING/FAILED (delayed success) -> SUCCEEDED + enrollment activation.

    Returns False if the transaction was already settled (replay/duplicate),
    is already refunded, or another transaction already paid for the same
    booking/course. Enrollment/XP/notifications therefore fire exactly once.
    """
    if txn.status in (PaymentStatus.SUCCEEDED, PaymentStatus.PARTIALLY_REFUNDED,
                      PaymentStatus.REFUNDED):
        return False
    if txn.status not in (PaymentStatus.PENDING, PaymentStatus.FAILED):
        return False
    if _already_paid(db, txn.payer_id, txn.booking_id,
                     txn.course_service_id, exclude_txn_id=txn.id):
        txn.status = PaymentStatus.FAILED  # duplicate checkout; never double-settle
        return False
    txn.status = PaymentStatus.SUCCEEDED
    if txn.course_service_id:
        enrollment = db.scalar(select(Enrollment).where(
            Enrollment.student_id == txn.payer_id,
            Enrollment.course_service_id == txn.course_service_id))
        if enrollment is None:
            enrollment = Enrollment(student_id=txn.payer_id,
                                    course_service_id=txn.course_service_id,
                                    status=EnrollmentStatus.ACTIVE)
            db.add(enrollment); db.flush()
        elif enrollment.status in (EnrollmentStatus.PENDING_PAYMENT,
                                   EnrollmentStatus.CANCELLED):
            enrollment.status = EnrollmentStatus.ACTIVE
            enrollment.completed_at = None
        course = db.get(TeacherService, txn.course_service_id)
        award_xp(db, txn.payer_id, "course_enroll", f"enroll:{enrollment.id}",
                 course.title if course else "Course")
        log_activity(db, txn.payer_id, "course_enrolled", "course",
                     txn.course_service_id)
        notify(db, txn.payer_id, "course_enrollment", "Enrollment confirmed",
               f"You are enrolled in '{course.title if course else 'your course'}'.",
               f"/courses/{txn.course_service_id}", template="enrollment",
               context={"course_title": course.title if course else "your course",
                        "course_url": f"/courses/{txn.course_service_id}"})
    label = _provider_label(txn)
    _send_payment_receipt(db, txn)
    if txn.payee_teacher_id:
        teacher = db.get(TeacherProfile, txn.payee_teacher_id)
        if teacher:
            notify(db, teacher.user_id, "payment", f"{label} payment received",
                   f"A payment of PKR {txn.amount_pkr:,} was recorded.",
                   "/dashboard/teacher", template="payment_receipt",
                   context={"amount_pkr": txn.amount_pkr,
                            "description": txn.description or "SkillBridge AI purchase",
                            "transaction_id": txn.id, "provider": txn.provider,
                            "provider_label": label,
                            "status": txn.status.value,
                            "history_url": f"{get_settings().frontend_url.rstrip('/')}/expert/earnings"})
    return True


def _apply_refund(db, txn: PaymentTransaction, amount: int) -> None:
    """Record a provider-confirmed refund (capped, concurrency-safe)."""
    result = db.execute(
        update(PaymentTransaction)
        .where(PaymentTransaction.id == txn.id,
               PaymentTransaction.refunded_pkr + amount
               <= PaymentTransaction.amount_pkr)
        .values(refunded_pkr=PaymentTransaction.refunded_pkr + amount))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Refund exceeds the remaining paid amount")
    db.refresh(txn)
    txn.status = PaymentStatus.REFUNDED if txn.refunded_pkr >= txn.amount_pkr \
        else PaymentStatus.PARTIALLY_REFUNDED
    if txn.status == PaymentStatus.REFUNDED and txn.course_service_id:
        enrollment = db.scalar(select(Enrollment).where(
            Enrollment.student_id == txn.payer_id,
            Enrollment.course_service_id == txn.course_service_id))
        if enrollment and enrollment.status in (EnrollmentStatus.ACTIVE,
                                                EnrollmentStatus.COMPLETED):
            enrollment.status = EnrollmentStatus.PENDING_PAYMENT


def _validated_return_url(url: str | None, settings) -> str | None:
    """Only allow browser return URLs on this platform's own origins.

    Prevents using the checkout endpoint as an open redirect / phishing hop
    via attacker-supplied success_url or cancel_url.
    """
    if url is None or not str(url).strip():
        return None
    candidate = str(url).strip()
    parsed = urlsplit(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(400, "success_url/cancel_url must be an absolute http(s) URL")
    origin = f"{parsed.scheme}://{parsed.netloc}".lower()
    allowed: set[str] = set()
    for configured in (settings.frontend_url, settings.stripe_success_url,
                       settings.stripe_cancel_url):
        if configured:
            p = urlsplit(configured)
            if p.scheme and p.netloc:
                allowed.add(f"{p.scheme}://{p.netloc}".lower())
    for configured in settings.cors_origin_list:
        p = urlsplit(configured)
        if p.scheme and p.netloc:
            allowed.add(f"{p.scheme}://{p.netloc}".lower())
    if origin not in allowed:
        raise HTTPException(400, "success_url/cancel_url origin is not allowed")
    return candidate


@router.post("/checkout/session", status_code=201,
             dependencies=[Depends(rate_limit("payment-checkout", limit=30))])
def checkout_session(payload: CheckoutSessionIn, db: Session = Depends(get_db),
                     user: User = Depends(student_only),
                     idempotency_key: str | None = Header(default=None)):
    settings = get_settings()
    success_url = _validated_return_url(payload.success_url, settings)
    cancel_url = _validated_return_url(payload.cancel_url, settings)
    amount, teacher_id, description = _resolve_purchase(
        db, user, payload.booking_id, payload.course_service_id)
    live = settings.payments_live_enabled
    if amount == 0:  # free items skip payment entirely (Blueprint §11.3)
        txn = PaymentTransaction(
            payer_id=user.id, payee_teacher_id=teacher_id,
            booking_id=payload.booking_id,
            course_service_id=payload.course_service_id, amount_pkr=0,
            provider_reference=f"free_{uuid.uuid4().hex[:24]}",
            description=description, is_sandbox=False, provider="free")
        db.add(txn); db.flush()
        _settle_success(db, txn)
        audit(db, user, "payment.free_enrollment", "payment", txn.id)
        db.commit(); db.refresh(txn)
        return {**txn_out(txn), "checkout_url": None, "form_fields": {}}
    # Idempotent replay: same key + payer returns the same transaction and
    # re-asks the provider with the same key (Stripe returns the original
    # session), instead of creating a second chargeable checkout.
    txn = None
    if idempotency_key:
        digest = hashlib.sha256(
            f"{user.id}:{payload.provider}:{idempotency_key}".encode()
        ).hexdigest()[:32]
        txn = db.scalar(select(PaymentTransaction).where(
            PaymentTransaction.provider_reference == f"{payload.provider}_idem_{digest}"))
        if txn is not None and txn.status != PaymentStatus.PENDING:
            return {**txn_out(txn), "checkout_url": None, "form_fields": {},
                    "idempotent_replay": True}
    if txn is None:
        reference = (f"{payload.provider}_idem_{digest}" if idempotency_key
                     else f"{payload.provider}_pending_{uuid.uuid4().hex[:24]}")
        txn = PaymentTransaction(
            payer_id=user.id, payee_teacher_id=teacher_id,
            booking_id=payload.booking_id,
            course_service_id=payload.course_service_id, amount_pkr=amount,
            provider_reference=reference, description=description,
            is_sandbox=not live, provider=payload.provider)
        db.add(txn); db.commit(); db.refresh(txn)
    try:
        provider = get_payment_provider(payload.provider, settings)
        result = provider.create_checkout(
            transaction_id=txn.id, amount_pkr=amount, description=description,
            customer_email=user.email, success_url=success_url,
            cancel_url=cancel_url,
            idempotency_key=idempotency_key or f"checkout:{txn.id}")
    except PaymentNotConfigured as exc:
        txn.status = PaymentStatus.FAILED; db.commit()
        raise HTTPException(503, str(exc)) from exc
    except PaymentProviderError as exc:
        txn.status = PaymentStatus.FAILED; db.commit()
        raise HTTPException(502, str(exc)) from exc
    if not idempotency_key:
        # Keep the idempotency reference when a key was supplied so replays
        # find this row; otherwise store the provider session/order id.
        clash = db.scalar(select(PaymentTransaction.id).where(
            PaymentTransaction.provider_reference == result.provider_reference,
            PaymentTransaction.id != txn.id))
        if clash is None:
            txn.provider_reference = result.provider_reference
    audit(db, user, f"payment.{payload.provider}_checkout_created",
          "payment", txn.id, f"mode={result.mode}")
    db.commit(); db.refresh(txn)
    return {**txn_out(txn), "checkout_url": result.checkout_url,
            "form_fields": result.form_fields, "mode": result.mode}


def _find_txn(db, transaction_id=None, provider_reference=None,
              payment_reference=None):
    txn = db.get(PaymentTransaction, transaction_id) if transaction_id else None
    if txn is None and provider_reference:
        txn = db.scalar(select(PaymentTransaction).where(
            PaymentTransaction.provider_reference == provider_reference))
    if txn is None and payment_reference:
        txn = db.scalar(select(PaymentTransaction).where(
            PaymentTransaction.provider_payment_reference == payment_reference))
    return txn


def _claim_webhook(db, provider: str, event_id: str | None,
                   event_type: str) -> tuple[WebhookEvent | None, bool]:
    """Claim a signed provider event id in the de-duplication ledger.

    Returns (row, duplicate). Without an event id we return (None, False) and
    rely on the transaction state machine for replay safety.
    """
    if not event_id:
        return None, False
    existing = db.scalar(select(WebhookEvent).where(
        WebhookEvent.provider == provider, WebhookEvent.event_id == event_id))
    if existing is not None:
        return existing, True
    hook = WebhookEvent(provider=provider, event_id=event_id,
                        event_type=(event_type or "unknown")[:120],
                        status="processing")
    try:
        with db.begin_nested():
            db.add(hook); db.flush()
    except IntegrityError:
        existing = db.scalar(select(WebhookEvent).where(
            WebhookEvent.provider == provider, WebhookEvent.event_id == event_id))
        return existing, True
    return hook, False


def _close_webhook(hook: WebhookEvent | None, status: str,
                   detail: str | None = None) -> None:
    if hook is not None:
        hook.status = status
        hook.detail = (detail or "")[:2000] or None


@router.post("/webhook/stripe")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    payload = await request.body()
    if not verify_stripe_signature(
            payload, request.headers.get("stripe-signature", ""),
            settings.stripe_webhook_secret):
        raise HTTPException(400, "Invalid Stripe webhook signature")
    try:
        event = json.loads(payload)
    except ValueError as exc:
        raise HTTPException(400, "Invalid webhook JSON") from exc
    if not isinstance(event, dict):
        raise HTTPException(400, "Webhook body must be an object")
    event_type = str(event.get("type") or "")
    event_id = str(event.get("id") or "").strip()[:200] or None
    # Fast duplicate response: signed event ids are processed at most once,
    # so duplicate deliveries never re-run side effects.
    if event_id:
        seen = db.scalar(select(WebhookEvent).where(
            WebhookEvent.provider == "stripe", WebhookEvent.event_id == event_id))
        if seen is not None:
            return {"received": True, "duplicate": True, "event_id": event_id,
                    "status": seen.status}
    obj = (event.get("data") or {}).get("object") or {}
    metadata = obj.get("metadata") or {}
    obj_id = str(obj.get("id") or "")
    payment_ref = (obj.get("payment_intent") or
                   (obj_id if obj_id.startswith("pi_") else None))
    txn = _find_txn(
        db,
        metadata.get("transaction_id") or obj.get("client_reference_id"),
        obj_id if obj_id.startswith("cs_") else None,
        payment_ref)
    if txn is None or txn.provider != "stripe":
        hook, dup = _claim_webhook(db, "stripe", event_id, event_type)
        if dup:
            return {"received": True, "duplicate": True, "event_id": event_id}
        _close_webhook(hook, "ignored", "unknown transaction")
        db.commit()
        return {"received": True, "ignored": "unknown transaction"}
    if event_type in ("checkout.session.completed",
                      "checkout.session.async_payment_succeeded",
                      "payment_intent.succeeded"):
        paid_status = obj.get("payment_status")
        if event_type == "checkout.session.completed" and paid_status not in (None, "paid"):
            # Async methods complete unpaid first; wait for the success event.
            hook, dup = _claim_webhook(db, "stripe", event_id, event_type)
            if dup:
                return {"received": True, "duplicate": True, "event_id": event_id}
            _close_webhook(hook, "ignored", f"payment_status={paid_status}")
            db.commit()
            return {"received": True, "ignored": "session not paid yet"}
        # Validate amount/currency BEFORE claiming the event so a bad payload
        # can be corrected/retried; failed validation is never recorded.
        amount_minor = obj.get("amount_total", obj.get("amount_received",
                                                       obj.get("amount")))
        currency = (obj.get("currency") or "pkr").lower()
        if currency != settings.stripe_currency.lower() or (
                amount_minor is not None
                and minor_to_pkr(int(amount_minor)) != txn.amount_pkr):
            raise HTTPException(400, "Webhook amount/currency mismatch")
        hook, dup = _claim_webhook(db, "stripe", event_id, event_type)
        if dup:
            return {"received": True, "duplicate": True, "event_id": event_id,
                    "status": "SUCCEEDED"}
        if payment_ref and not txn.provider_payment_reference:
            txn.provider_payment_reference = str(payment_ref)[:120]
        settled = _settle_success(db, txn)
        audit(db, None, "payment.stripe_webhook_success", "payment", txn.id,
              event_type)
        _close_webhook(hook, "processed", event_type)
        db.commit()
        return {"received": True, "status": txn.status.value,
                "duplicate": not settled, "event_id": event_id}
    if event_type in ("checkout.session.expired",
                      "checkout.session.async_payment_failed",
                      "payment_intent.payment_failed"):
        hook, dup = _claim_webhook(db, "stripe", event_id, event_type)
        if dup:
            return {"received": True, "duplicate": True, "event_id": event_id}
        if txn.status == PaymentStatus.PENDING:
            txn.status = PaymentStatus.FAILED
            audit(db, None, "payment.stripe_webhook_failed", "payment",
                  txn.id, event_type)
        _close_webhook(hook, "processed", event_type)
        db.commit()
        return {"received": True, "status": txn.status.value,
                "event_id": event_id}
    if event_type == "charge.refunded":
        refunded_total = minor_to_pkr(int(obj.get("amount_refunded") or 0))
        hook, dup = _claim_webhook(db, "stripe", event_id, event_type)
        if dup:
            return {"received": True, "duplicate": True, "event_id": event_id,
                    "status": txn.status.value}
        delta = refunded_total - txn.refunded_pkr
        if delta > 0 and txn.status in PAID_STATUSES:
            _apply_refund(db, txn, delta)
            audit(db, None, "payment.stripe_webhook_refund", "payment",
                  txn.id, f"PKR {delta}")
            notify(db, txn.payer_id, "payment_refund", "Refund recorded",
                   f"A refund of PKR {delta:,} was recorded for your payment.",
                   "/dashboard/student", template="payment_refund",
                   context={"amount_pkr": delta,
                            "description": txn.description or "your purchase"})
            _close_webhook(hook, "processed", f"PKR {delta}")
        else:
            _close_webhook(hook, "ignored",
                           f"refund delta={delta} status={txn.status.value}")
        db.commit()
        return {"received": True, "status": txn.status.value,
                "event_id": event_id}
    hook, dup = _claim_webhook(db, "stripe", event_id, event_type)
    if dup:
        return {"received": True, "duplicate": True, "event_id": event_id}
    _close_webhook(hook, "ignored", event_type)
    db.commit()
    return {"received": True, "ignored": event_type}


async def _wallet_callback(request: Request, db: Session, provider_name: str):
    settings = get_settings()
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            fields = await request.json()
        except ValueError as exc:
            raise HTTPException(400, "Invalid callback JSON") from exc
        if not isinstance(fields, dict):
            raise HTTPException(400, "Callback must be an object")
    else:
        fields = dict(await request.form())
    fields = {str(k): str(v) for k, v in fields.items()}
    header_sig = request.headers.get("x-signature", "")
    if header_sig and not any(k.lower() in ("signature", "pp_securehash")
                              for k in fields):
        fields["signature"] = header_sig
    provider = get_payment_provider(provider_name, settings)
    if provider_name == "jazzcash":
        verified = provider.verify_callback(fields)
    else:
        verified = verify_callback_signature(
            fields, settings.easypaisa_api_key)
    if not verified:
        raise HTTPException(400, f"Invalid {provider_name} callback signature")
    success, transaction_id, amount_pkr = provider.callback_outcome(fields)
    txn = _find_txn(db, transaction_id, transaction_id)
    if txn is None or txn.provider != provider_name:
        return {"received": True, "ignored": "unknown transaction"}
    if amount_pkr is not None and amount_pkr != txn.amount_pkr:
        raise HTTPException(400, "Callback amount mismatch")
    if success:
        settled = _settle_success(db, txn)
        audit(db, None, f"payment.{provider_name}_callback_success",
              "payment", txn.id)
        db.commit()
        return {"received": True, "status": txn.status.value,
                "duplicate": not settled}
    if txn.status == PaymentStatus.PENDING:
        txn.status = PaymentStatus.FAILED
        audit(db, None, f"payment.{provider_name}_callback_failed",
              "payment", txn.id)
        db.commit()
    return {"received": True, "status": txn.status.value}


@router.post("/webhook/easypaisa")
async def easypaisa_webhook(request: Request, db: Session = Depends(get_db)):
    return await _wallet_callback(request, db, "easypaisa")


@router.post("/webhook/jazzcash")
async def jazzcash_webhook(request: Request, db: Session = Depends(get_db)):
    return await _wallet_callback(request, db, "jazzcash")


@router.post("/refund")
def provider_refund(payload: ProviderRefundIn, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user),
                    idempotency_key: str | None = Header(default=None)):
    """Refund via the original provider (sandbox rows stay simulated)."""
    txn = db.get(PaymentTransaction, payload.transaction_id)
    if txn is None or (txn.payer_id != user.id and user.role != Role.ADMIN):
        raise HTTPException(404, "Transaction not found")
    if txn.status not in PAID_STATUSES:
        raise HTTPException(409, "Only successful payments can be refunded")
    remaining = txn.amount_pkr - txn.refunded_pkr
    amount = payload.amount_pkr or remaining
    if amount > remaining:
        raise HTTPException(400, "Refund exceeds the remaining paid amount")
    if txn.provider not in ("sandbox", "free"):
        try:
            get_payment_provider(txn.provider, get_settings()).refund(
                provider_reference=txn.provider_reference, amount_pkr=amount,
                idempotency_key=idempotency_key
                or f"refund:{txn.id}:{txn.refunded_pkr + amount}")
        except PaymentNotConfigured as exc:
            raise HTTPException(503, str(exc)) from exc
        except PaymentProviderError as exc:
            raise HTTPException(502, str(exc)) from exc
    _apply_refund(db, txn, amount)
    audit(db, user, f"payment.{txn.provider}_refund", "payment", txn.id,
          f"PKR {amount}")
    notify(db, txn.payer_id, "payment_refund", "Refund recorded",
           f"A refund of PKR {amount:,} was recorded.", "/dashboard/student",
           template="payment_refund",
           context={"amount_pkr": amount,
                    "description": txn.description or "your purchase"})
    db.commit(); db.refresh(txn)
    return txn_out(txn)


@router.get("/earnings/mine")
def my_earnings(db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    """Teacher earnings ledger over settled transactions (no payouts)."""
    if user.role != Role.TEACHER or not user.teacher_profile:
        raise HTTPException(403, "Earnings are available to teachers")
    teacher_id = user.teacher_profile.id
    rows = db.execute(
        select(PaymentTransaction.provider, PaymentTransaction.is_sandbox,
               PaymentTransaction.status,
               func.count(PaymentTransaction.id),
               func.coalesce(func.sum(PaymentTransaction.amount_pkr), 0),
               func.coalesce(func.sum(PaymentTransaction.refunded_pkr), 0))
        .where(PaymentTransaction.payee_teacher_id == teacher_id)
        .group_by(PaymentTransaction.provider,
                  PaymentTransaction.is_sandbox,
                  PaymentTransaction.status)).all()
    gross = refunded = pending = 0
    settled_count = 0
    by_provider: dict[str, dict] = {}
    for provider, is_sandbox, status, count, total, refund_total in rows:
        entry = by_provider.setdefault(provider, {
            "provider": provider, "gross_pkr": 0, "refunded_pkr": 0,
            "net_pkr": 0, "pending_pkr": 0, "settled_count": 0,
            "mode": "sandbox" if provider == "sandbox"
                    else "test" if is_sandbox else "live"})
        if status in PAID_STATUSES or status == PaymentStatus.REFUNDED:
            gross += total; refunded += refund_total
            settled_count += count
            entry["gross_pkr"] += total
            entry["refunded_pkr"] += refund_total
            entry["settled_count"] += count
        elif status == PaymentStatus.PENDING:
            pending += total
            entry["pending_pkr"] += total
    for entry in by_provider.values():
        entry["net_pkr"] = entry["gross_pkr"] - entry["refunded_pkr"]
    return {"currency": "PKR", "gross_pkr": gross, "refunded_pkr": refunded,
            "net_pkr": gross - refunded, "pending_pkr": pending,
            "settled_count": settled_count,
            "by_provider": sorted(by_provider.values(),
                                  key=lambda e: e["provider"]),
            "mode": get_settings().payments_mode,
            "note": "Ledger only: payouts to bank/wallet are out of scope; "
                    "sandbox/test rows are not real money."}
