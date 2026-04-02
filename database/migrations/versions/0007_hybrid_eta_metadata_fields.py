"""add hybrid eta metadata and recommendation explanation fields

Revision ID: 0007_hybrid_eta_metadata_fields
Revises: 0006_satobs_landsat_anchor_diagnostics
Create Date: 2026-03-12
"""

from alembic import op
import sqlalchemy as sa


revision = '0007_hybrid_eta_metadata_fields'
down_revision = '0006_satobs_landsat_anchor_diagnostics'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ET component lineage + confidence metadata
    op.add_column('et_results', sa.Column('eta_engine_version', sa.String(length=32), nullable=True))
    op.add_column('et_results', sa.Column('etf_thermal', sa.Float(), nullable=True))
    op.add_column('et_results', sa.Column('etf_proxy', sa.Float(), nullable=True))
    op.add_column('et_results', sa.Column('interp_distance_days', sa.Integer(), nullable=True))
    op.add_column('et_results', sa.Column('nearest_thermal_day', sa.Date(), nullable=True))
    op.add_column('et_results', sa.Column('days_since_clear_thermal', sa.Integer(), nullable=True))
    op.add_column('et_results', sa.Column('thermal_valid_frac', sa.Float(), nullable=True))
    op.add_column('et_results', sa.Column('thermal_anchor_spread_c', sa.Float(), nullable=True))
    op.add_column('et_results', sa.Column('signal_agreement', sa.Float(), nullable=True))
    op.add_column('et_results', sa.Column('weather_ok', sa.Boolean(), nullable=True))
    op.add_column('et_results', sa.Column('confidence_components', sa.String(length=512), nullable=True))

    # Water balance details
    op.add_column('water_balance_daily', sa.Column('deep_perc_mm', sa.Float(), nullable=True))
    op.add_column('water_balance_daily', sa.Column('depletion_frac', sa.Float(), nullable=True))
    op.add_column('water_balance_daily', sa.Column('wb_explanation', sa.String(length=512), nullable=True))

    # Recommendation strategy/explanation outputs
    op.add_column('recommendations', sa.Column('strategy_code', sa.String(length=48), nullable=True))
    op.add_column('recommendations', sa.Column('trigger', sa.String(length=48), nullable=True))
    op.add_column('recommendations', sa.Column('target_refill_fraction', sa.Float(), nullable=True))
    op.add_column('recommendations', sa.Column('target_depletion_mm', sa.Float(), nullable=True))
    op.add_column('recommendations', sa.Column('gross_depth_mm', sa.Float(), nullable=True))
    op.add_column('recommendations', sa.Column('net_depth_mm', sa.Float(), nullable=True))
    op.add_column('recommendations', sa.Column('explanation', sa.String(length=512), nullable=True))


def downgrade() -> None:
    op.drop_column('recommendations', 'explanation')
    op.drop_column('recommendations', 'net_depth_mm')
    op.drop_column('recommendations', 'gross_depth_mm')
    op.drop_column('recommendations', 'target_depletion_mm')
    op.drop_column('recommendations', 'target_refill_fraction')
    op.drop_column('recommendations', 'trigger')
    op.drop_column('recommendations', 'strategy_code')

    op.drop_column('water_balance_daily', 'wb_explanation')
    op.drop_column('water_balance_daily', 'depletion_frac')
    op.drop_column('water_balance_daily', 'deep_perc_mm')

    op.drop_column('et_results', 'confidence_components')
    op.drop_column('et_results', 'weather_ok')
    op.drop_column('et_results', 'signal_agreement')
    op.drop_column('et_results', 'thermal_anchor_spread_c')
    op.drop_column('et_results', 'thermal_valid_frac')
    op.drop_column('et_results', 'days_since_clear_thermal')
    op.drop_column('et_results', 'nearest_thermal_day')
    op.drop_column('et_results', 'interp_distance_days')
    op.drop_column('et_results', 'etf_proxy')
    op.drop_column('et_results', 'etf_thermal')
    op.drop_column('et_results', 'eta_engine_version')
