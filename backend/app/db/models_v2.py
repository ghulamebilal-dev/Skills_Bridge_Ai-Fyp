"""Blueprint v2 additions: events, certificates, guardian consent, crisis contacts.
NOTE ASSUMPTION: existing schema uses UUID string PKs (not blueprint BIGINT);
kept for compatibility with the tested codebase. On PostgreSQL the Alembic
migration also creates the mental_health schema + restricted role grants
(R-04); SQLite dev/test uses the same tables without schema separation,
documented as a limitation in docs/reports/."""
import enum, secrets, string, uuid
from datetime import datetime
from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.models import TimestampMixin
from app.db.session import Base

def _uuid(): return str(uuid.uuid4())
def cert_code(): return "".join(secrets.choice(string.ascii_uppercase+"234567") for _ in range(12))

class EventStatus(str, enum.Enum):
    DRAFT="draft"; PUBLISHED="published"; CLOSED="closed"; LIVE="live"; COMPLETED="completed"; CANCELLED="cancelled"

class Event(Base, TimestampMixin):
    __tablename__="events"
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=_uuid)
    host_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True,nullable=False)
    kind: Mapped[str]=mapped_column(String(20),default="workshop",nullable=False)  # workshop|seminar
    title: Mapped[str]=mapped_column(String(240),nullable=False)
    description: Mapped[str|None]=mapped_column(Text)
    starts_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    price_pkr: Mapped[int]=mapped_column(Integer,default=0,nullable=False)
    capacity: Mapped[int]=mapped_column(Integer,default=100,nullable=False)
    status: Mapped[EventStatus]=mapped_column(Enum(EventStatus,native_enum=False,length=20),default=EventStatus.DRAFT,nullable=False)
    registrations=relationship("EventRegistration",back_populates="event",cascade="all, delete-orphan")

class EventRegistration(Base, TimestampMixin):
    __tablename__="event_registrations"
    __table_args__=(UniqueConstraint("event_id","student_id",name="uq_event_student"),)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=_uuid)
    event_id: Mapped[str]=mapped_column(ForeignKey("events.id",ondelete="CASCADE"),index=True,nullable=False)
    student_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True,nullable=False)
    status: Mapped[str]=mapped_column(String(30),default="registered",nullable=False)
    attended: Mapped[bool]=mapped_column(Boolean,default=False,nullable=False)
    certificate_code: Mapped[str|None]=mapped_column(String(12),unique=True,index=True)
    event=relationship("Event",back_populates="registrations")

class GuardianConsent(Base, TimestampMixin):
    __tablename__="guardian_consents"
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=_uuid)
    student_id: Mapped[str]=mapped_column(ForeignKey("users.id",ondelete="CASCADE"),unique=True,index=True,nullable=False)
    date_of_birth: Mapped[object|None]=mapped_column(Date)
    guardian_email: Mapped[str|None]=mapped_column(String(320))
    token_hash: Mapped[str|None]=mapped_column(String(128),index=True)
    expires_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True))

class CrisisContact(Base, TimestampMixin):
    __tablename__="crisis_contacts"
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=_uuid)
    name: Mapped[str]=mapped_column(String(200),nullable=False)
    phone: Mapped[str]=mapped_column(String(60),nullable=False)
    note: Mapped[str|None]=mapped_column(String(400))
    verified: Mapped[bool]=mapped_column(Boolean,default=False,nullable=False)  # [VERIFY] before release
    active: Mapped[bool]=mapped_column(Boolean,default=True,nullable=False)
