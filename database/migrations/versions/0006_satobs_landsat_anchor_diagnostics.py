"""persist landsat anchor diagnostics on satellite observations

Revision ID: 0006_satobs_landsat_anchor_diagnostics
Revises: 0005_weather_et0_provenance
Create Date: 2026-03-11
"""

from alembic import op
import sqlalchemy as sa


revision = '0006_satobs_landsat_anchor_diagnostics'
down_revision = '0005_weather_et0_provenance'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('satellite_observations', sa.Column('thermal_anchor_etf', sa.Float(), nullable=True))
    op.add_column('satellite_observations', sa.Column('thermal_anchor_spread_c', sa.Float(), nullable=True))
    op.add_column('satellite_observations', sa.Column('thermal_source_mode', sa.String(length=32), nullable=True))
    op.add_column('satellite_observations', sa.Column('thermal_qa_diag', sa.String(length=256), nullable=True))


def downgrade() -> None:
    op.drop_column('satellite_observations', 'thermal_qa_diag')
    op.drop_column('satellite_observations', 'thermal_source_mode')
    op.drop_column('satellite_observations', 'thermal_anchor_spread_c')
    op.drop_column('satellite_observations', 'thermal_anchor_etf')
