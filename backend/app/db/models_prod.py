"""Production-hardening tables: transactional email delivery tracking,
provider webhook event de-duplication, and structured research publications.

Kept in a separate module so earlier phase models stay untouched and the
Alembic migration below can be applied/downgraded independently.
"""
from datetime import datetime, timezone

from sqlalchemy import (DateTime, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models import TimestampMixin, _uuid
from app.db.session import Base


class EmailDelivery(Base, TimestampMixin):
    """One row per transactional email (no message body, token, OTP or
    password is stored in plaintext: template tracking metadata only, plus an
    encrypted-at-rest payload that is cleared on every terminal status)."""
    __tablename__ = "email_deliveries"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_email_delivery_dedupe"),
        Index("ix_email_deliveries_queue", "status", "next_attempt_at"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True)
    to_email: Mapped[str] = mapped_column(String(320), index=True, nullable=False)
    template: Mapped[str] = mapped_column(String(80), nullable=False)
    subject: Mapped[str] = mapped_column(String(240), nullable=False)
    # queued | processing | retrying | sent (SMTP accepted) | delivered |
    # bounced | complained | failed
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True,
                                        nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=1,
                                              server_default="1", nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    dedupe_key: Mapped[str | None] = mapped_column(String(160))
    # RFC Message-ID used in the outgoing header (without angle brackets), so
    # provider webhooks can correlate delivered/bounced/complained events.
    message_id: Mapped[str | None] = mapped_column(String(200), index=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(120))
    # AES-like authenticated encryption of the template context at rest.
    payload_encrypted: Mapped[str | None] = mapped_column(Text)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(80))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bounced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    complained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WebhookEvent(Base, TimestampMixin):
    """De-duplication ledger for signed provider webhooks (Stripe etc.)."""
    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_webhook_provider_event"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    event_id: Mapped[str] = mapped_column(String(200), nullable=False)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="processed", nullable=False)
    # processed | ignored | duplicate
    detail: Mapped[str | None] = mapped_column(Text)


class ResearchPublication(Base, TimestampMixin):
    """A researcher's publication record shown on their public profile."""
    __tablename__ = "research_publications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    researcher_id: Mapped[str] = mapped_column(
        ForeignKey("researcher_profiles.id", ondelete="CASCADE"),
        index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    authors: Mapped[str | None] = mapped_column(String(500))
    venue: Mapped[str | None] = mapped_column(String(300))
    year: Mapped[int | None] = mapped_column(Integer)
    doi: Mapped[str | None] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(String(500))
    abstract: Mapped[str | None] = mapped_column(Text)
    researcher = relationship("ResearcherProfile")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)
