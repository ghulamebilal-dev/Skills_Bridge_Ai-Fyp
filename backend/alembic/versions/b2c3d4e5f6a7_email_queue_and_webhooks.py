"""Durable email queue fields: encrypted payload, retry/backoff scheduling,
worker lease fields, correlation ids and provider webhook timestamps.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
"""
from alembic import op
import sqlalchemy as sa

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("email_deliveries") as batch:
        batch.add_column(sa.Column("max_attempts", sa.Integer(),
                                   nullable=False, server_default="1"))
        batch.add_column(sa.Column("message_id", sa.String(200), nullable=True))
        batch.add_column(sa.Column("provider_message_id", sa.String(120), nullable=True))
        batch.add_column(sa.Column("payload_encrypted", sa.Text(), nullable=True))
        batch.add_column(sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("locked_by", sa.String(80), nullable=True))
        batch.add_column(sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("bounced_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("complained_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_email_deliveries_message_id", "email_deliveries",
                    ["message_id"])
    op.create_index("ix_email_deliveries_queue", "email_deliveries",
                    ["status", "next_attempt_at"])


def downgrade() -> None:
    op.drop_index("ix_email_deliveries_queue", table_name="email_deliveries")
    op.drop_index("ix_email_deliveries_message_id", table_name="email_deliveries")
    with op.batch_alter_table("email_deliveries") as batch:
        batch.drop_column("complained_at")
        batch.drop_column("bounced_at")
        batch.drop_column("delivered_at")
        batch.drop_column("locked_by")
        batch.drop_column("locked_at")
        batch.drop_column("last_attempt_at")
        batch.drop_column("next_attempt_at")
        batch.drop_column("payload_encrypted")
        batch.drop_column("provider_message_id")
        batch.drop_column("message_id")
        batch.drop_column("max_attempts")
