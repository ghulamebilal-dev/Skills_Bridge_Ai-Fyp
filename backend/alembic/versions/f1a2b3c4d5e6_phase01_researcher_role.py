"""Phase 01 exact-UI: Researcher / Mentor role.

users.role is a VARCHAR (native_enum=False), so the new RESEARCHER value
needs no database enum change; this migration adds the two new tables.
Revision ID: f1a2b3c4d5e6
Revises: e5f6a7b8c9d0
"""
from alembic import op
import sqlalchemy as sa

revision = "f1a2b3c4d5e6"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "researcher_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  unique=True, nullable=False),
        sa.Column("headline", sa.String(200)),
        sa.Column("bio", sa.Text()),
        sa.Column("institution", sa.String(200)),
        sa.Column("research_interests", sa.Text()),
        sa.Column("expertise", sa.Text()),
        sa.Column("languages", sa.String(300), server_default="English, Urdu", nullable=False),
        sa.Column("experience_years", sa.Integer(), server_default="0", nullable=False),
        sa.Column("verification_status", sa.String(20), server_default="PENDING",
                  nullable=False, index=True),
        sa.Column("verification_note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "researcher_mentorship_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("researcher_id", sa.String(36),
                  sa.ForeignKey("researcher_profiles.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("student_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("topic", sa.String(200), nullable=False),
        sa.Column("message", sa.Text()),
        sa.Column("status", sa.String(20), server_default="PENDING",
                  nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("researcher_mentorship_requests")
    op.drop_table("researcher_profiles")
