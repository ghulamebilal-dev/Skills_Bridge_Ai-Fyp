"""payment refund cap constraint

Revision ID: c7e2a91f4b60
Revises: ad94c0616d3a
Create Date: 2026-12-12

Guarantees refunded_pkr can never exceed amount_pkr at the database level
(defence in depth behind the conditional-update refund in the API).
Existing over-refunded rows (possible via the old check-then-act refund)
are clamped to the paid amount before the constraint is added.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c7e2a91f4b60'
down_revision: Union[str, Sequence[str], None] = 'ad94c0616d3a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE payment_transactions SET refunded_pkr = amount_pkr "
        "WHERE refunded_pkr > amount_pkr")
    with op.batch_alter_table('payment_transactions') as batch:
        batch.create_check_constraint(
            'ck_payment_refund_cap', 'refunded_pkr <= amount_pkr')
        batch.create_check_constraint(
            'ck_payment_refunded_nonneg', 'refunded_pkr >= 0')


def downgrade() -> None:
    with op.batch_alter_table('payment_transactions') as batch:
        batch.drop_constraint('ck_payment_refunded_nonneg', type_='check')
        batch.drop_constraint('ck_payment_refund_cap', type_='check')
