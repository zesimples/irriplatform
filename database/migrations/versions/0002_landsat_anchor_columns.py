"""add landsat anchor diagnostics columns

Revision ID: 0002_landsat_anchor_columns
Revises: 0001_baseline
Create Date: 2026-03-10
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0002_landsat_anchor_columns'
down_revision = '0001_baseline'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('satellite_observations', sa.Column('lst_p10', sa.Float(), nullable=True))
    op.add_column('satellite_observations', sa.Column('lst_p90', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('satellite_observations', 'lst_p90')
    op.drop_column('satellite_observations', 'lst_p10')
