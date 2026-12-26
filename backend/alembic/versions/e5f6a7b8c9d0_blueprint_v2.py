"""Blueprint v2: events, registrations/certificates, guardian consent,
crisis contacts; mental_health schema on PostgreSQL (R-04).
Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
"""
from alembic import op
import sqlalchemy as sa
revision="e5f6a7b8c9d0"; down_revision="d4e5f6a7b8c9"; branch_labels=None; depends_on=None
def upgrade():
    op.create_table("events",sa.Column("id",sa.String(36),primary_key=True),
      sa.Column("host_id",sa.String(36),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True),
      sa.Column("kind",sa.String(20),nullable=False,server_default="workshop"),
      sa.Column("title",sa.String(240),nullable=False),sa.Column("description",sa.Text),
      sa.Column("starts_at",sa.DateTime(timezone=True)),sa.Column("ends_at",sa.DateTime(timezone=True)),
      sa.Column("price_pkr",sa.Integer,nullable=False,server_default="0"),
      sa.Column("capacity",sa.Integer,nullable=False,server_default="100"),
      sa.Column("status",sa.String(20),nullable=False,server_default="draft"),
      sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now()),
      sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now()))
    op.create_table("event_registrations",sa.Column("id",sa.String(36),primary_key=True),
      sa.Column("event_id",sa.String(36),sa.ForeignKey("events.id",ondelete="CASCADE"),nullable=False,index=True),
      sa.Column("student_id",sa.String(36),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False,index=True),
      sa.Column("status",sa.String(30),nullable=False,server_default="registered"),
      sa.Column("attended",sa.Boolean,nullable=False,server_default=sa.false()),
      sa.Column("certificate_code",sa.String(12),unique=True,index=True),
      sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now()),
      sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now()),
      sa.UniqueConstraint("event_id","student_id",name="uq_event_student"))
    op.create_table("guardian_consents",sa.Column("id",sa.String(36),primary_key=True),
      sa.Column("student_id",sa.String(36),sa.ForeignKey("users.id",ondelete="CASCADE"),unique=True,nullable=False,index=True),
      sa.Column("date_of_birth",sa.Date),sa.Column("guardian_email",sa.String(320)),
      sa.Column("token_hash",sa.String(128),index=True),
      sa.Column("expires_at",sa.DateTime(timezone=True)),sa.Column("confirmed_at",sa.DateTime(timezone=True)),
      sa.Column("revoked_at",sa.DateTime(timezone=True)),
      sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now()),
      sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now()))
    op.create_table("crisis_contacts",sa.Column("id",sa.String(36),primary_key=True),
      sa.Column("name",sa.String(200),nullable=False),sa.Column("phone",sa.String(60),nullable=False),
      sa.Column("note",sa.String(400)),sa.Column("verified",sa.Boolean,nullable=False,server_default=sa.false()),
      sa.Column("active",sa.Boolean,nullable=False,server_default=sa.true()),
      sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now()),
      sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now()))
    if op.get_bind().dialect.name=="postgresql":
        op.execute("CREATE SCHEMA IF NOT EXISTS mental_health")
        op.execute("REVOKE ALL ON SCHEMA mental_health FROM PUBLIC")
        # Role creation needs superuser; documented in setup guide. Grant if exists:
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname='mental_health_service')
          THEN GRANT USAGE ON SCHEMA mental_health TO mental_health_service; END IF; END $$""")
def downgrade():
    for t in ("crisis_contacts","guardian_consents","event_registrations","events"): op.drop_table(t)
