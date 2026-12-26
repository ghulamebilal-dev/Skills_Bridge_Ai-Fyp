"""Phase 02 dashboards: profile fields for teacher / researcher / psychologist.

Adds only nullable (or server-defaulted) columns, so upgrading a Phase 01
database with existing rows is safe and needs no backfill:
- teacher_profiles.hourly_price_pkr / expertise
- researcher_profiles.publications / academic_background / weekly_availability
- psychologist_profiles.qualifications / verification_note / weekly_availability
  (weekly_availability is a JSON list of {weekday,start,end} mirroring the
  psychologist_availability table, which remains the booking source)

Revision ID: a7b8c9d0e1f2
Revises: f1a2b3c4d5e6
"""
from alembic import op
import sqlalchemy as sa

revision = "a7b8c9d0e1f2"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None

_COLUMNS = {
    "teacher_profiles": [
        sa.Column("hourly_price_pkr", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("expertise", sa.Text()),
    ],
    "researcher_profiles": [
        sa.Column("publications", sa.Text()),
        sa.Column("academic_background", sa.Text()),
        sa.Column("weekly_availability", sa.Text()),
    ],
    "psychologist_profiles": [
        sa.Column("qualifications", sa.Text()),
        sa.Column("verification_note", sa.Text()),
        sa.Column("weekly_availability", sa.Text()),
    ],
}


def upgrade() -> None:
    for table, columns in _COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.add_column(column)


def downgrade() -> None:
    for table, columns in _COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in reversed(columns):
                batch.drop_column(column.name)
