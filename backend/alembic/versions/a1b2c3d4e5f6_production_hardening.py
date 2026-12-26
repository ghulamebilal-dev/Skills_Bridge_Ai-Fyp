"""Production hardening: email delivery ledger, webhook event dedupe,
refresh-token session metadata, and structured research publications.

Revision ID: a1b2c3d4e5f6
Revises: f7a8b9c0d1e2
"""
from alembic import op
import sqlalchemy as sa

revision = "a1b2c3d4e5f6"
down_revision = "f7a8b9c0d1e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_deliveries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("to_email", sa.String(320), nullable=False),
        sa.Column("template", sa.String(80), nullable=False),
        sa.Column("subject", sa.String(240), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.String(160), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("dedupe_key", name="uq_email_delivery_dedupe"),
    )
    op.create_index("ix_email_deliveries_to_email", "email_deliveries", ["to_email"])
    op.create_index("ix_email_deliveries_user_id", "email_deliveries", ["user_id"])
    op.create_index("ix_email_deliveries_status", "email_deliveries", ["status"])

    op.create_table(
        "webhook_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("event_id", sa.String(200), nullable=False),
        sa.Column("event_type", sa.String(120), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="processed"),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "event_id", name="uq_webhook_provider_event"),
    )

    with op.batch_alter_table("refresh_tokens") as batch:
        batch.add_column(sa.Column("user_agent", sa.String(300), nullable=True))
        batch.add_column(sa.Column("ip_address", sa.String(64), nullable=True))
        batch.add_column(sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("action_tokens") as batch:
        batch.add_column(sa.Column("attempts", sa.Integer(), nullable=False,
                                   server_default="0"))

    with op.batch_alter_table("payment_transactions") as batch:
        batch.add_column(sa.Column("provider_payment_reference",
                                   sa.String(120), nullable=True))
    op.create_index("ix_payment_transactions_provider_payment_reference",
                    "payment_transactions", ["provider_payment_reference"])

    op.create_table(
        "research_publications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("researcher_id", sa.String(36),
                  sa.ForeignKey("researcher_profiles.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("authors", sa.String(500), nullable=True),
        sa.Column("venue", sa.String(300), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("doi", sa.String(200), nullable=True),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column("abstract", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_research_publications_researcher_id",
                    "research_publications", ["researcher_id"])


def downgrade() -> None:
    op.drop_index("ix_research_publications_researcher_id",
                  table_name="research_publications")
    op.drop_table("research_publications")
    op.drop_index("ix_payment_transactions_provider_payment_reference",
                  table_name="payment_transactions")
    with op.batch_alter_table("payment_transactions") as batch:
        batch.drop_column("provider_payment_reference")
    with op.batch_alter_table("action_tokens") as batch:
        batch.drop_column("attempts")
    with op.batch_alter_table("refresh_tokens") as batch:
        batch.drop_column("last_used_at")
        batch.drop_column("ip_address")
        batch.drop_column("user_agent")
    op.drop_table("webhook_events")
    op.drop_index("ix_email_deliveries_status", table_name="email_deliveries")
    op.drop_index("ix_email_deliveries_user_id", table_name="email_deliveries")
    op.drop_index("ix_email_deliveries_to_email", table_name="email_deliveries")
    op.drop_table("email_deliveries")
