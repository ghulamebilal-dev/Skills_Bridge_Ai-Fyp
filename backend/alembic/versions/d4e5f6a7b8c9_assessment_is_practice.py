"""assessment is_practice: adaptive practice bank separation.

Adaptive (IRT) sessions give per-answer correctness feedback, so they must
only draw from practice assessments. Graded assessments default to
is_practice=false and are excluded from the adaptive pool (answer-key
oracle protection, Phase 3 deep-E2E audit).

Revision ID: d4e5f6a7b8c9
Revises: 212151f151af
Create Date: 2026-12-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "212151f151af"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("assessments") as batch:
        batch.add_column(sa.Column(
            "is_practice", sa.Boolean(), nullable=False,
            server_default=sa.false()))
    op.create_index("ix_assessments_is_practice", "assessments",
                    ["is_practice"])


def downgrade() -> None:
    op.drop_index("ix_assessments_is_practice", table_name="assessments")
    with op.batch_alter_table("assessments") as batch:
        batch.drop_column("is_practice")
