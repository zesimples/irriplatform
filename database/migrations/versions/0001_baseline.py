"""baseline schema

Revision ID: 0001_baseline
Revises: 
Create Date: 2026-03-10
"""

from alembic import op
import sqlalchemy as sa
from geoalchemy2 import Geometry

# revision identifiers, used by Alembic.
revision = '0001_baseline'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS postgis')

    op.create_table(
        'fields',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(length=160), nullable=False),
        sa.Column('farm_id', sa.String(length=64), nullable=False),
        sa.Column('area_ha', sa.Float(), nullable=True),
        sa.Column('geom', Geometry('MULTIPOLYGON', srid=4326), nullable=False),
        sa.Column('crop_type', sa.String(length=32), nullable=False),
        sa.Column('soil_type', sa.String(length=32), nullable=False),
        sa.Column('irrigation_system', sa.String(length=32), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
    )
    op.create_index('ix_fields_name', 'fields', ['name'])
    op.create_index('ix_fields_farm_id', 'fields', ['farm_id'])

    op.create_table(
        'weather_daily',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('tmin_c', sa.Float(), nullable=True),
        sa.Column('tmax_c', sa.Float(), nullable=True),
        sa.Column('rh_mean_pct', sa.Float(), nullable=True),
        sa.Column('wind_2m_ms', sa.Float(), nullable=True),
        sa.Column('rs_mj_m2_day', sa.Float(), nullable=True),
        sa.Column('et0_mm', sa.Float(), nullable=False),
        sa.Column('rain_mm', sa.Float(), nullable=False),
        sa.Column('qa_flag', sa.String(length=32), nullable=False),
        sa.UniqueConstraint('field_id', 'day', name='uq_weather_field_day'),
    )
    op.create_index('ix_weather_daily_field_id', 'weather_daily', ['field_id'])
    op.create_index('ix_weather_daily_day', 'weather_daily', ['day'])

    op.create_table(
        'satellite_observations',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('sensor', sa.String(length=24), nullable=False),
        sa.Column('ndvi_p50', sa.Float(), nullable=True),
        sa.Column('ndre_p50', sa.Float(), nullable=True),
        sa.Column('evi_p50', sa.Float(), nullable=True),
        sa.Column('lst_p50', sa.Float(), nullable=True),
        sa.Column('cloud_frac', sa.Float(), nullable=True),
        sa.Column('valid_frac', sa.Float(), nullable=True),
        sa.Column('qa_flag', sa.String(length=32), nullable=False),
        sa.UniqueConstraint('field_id', 'day', 'sensor', name='uq_satobs_field_day_sensor'),
    )
    op.create_index('ix_satellite_observations_field_id', 'satellite_observations', ['field_id'])
    op.create_index('ix_satellite_observations_day', 'satellite_observations', ['day'])
    op.create_index('ix_satellite_observations_sensor', 'satellite_observations', ['sensor'])

    op.create_table(
        'irrigation_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('mm', sa.Float(), nullable=False),
        sa.Column('source', sa.String(length=16), nullable=False),
        sa.Column('efficiency', sa.Float(), nullable=False),
        sa.Column('note', sa.String(length=512), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
    )
    op.create_index('ix_irrigation_events_field_id', 'irrigation_events', ['field_id'])
    op.create_index('ix_irrigation_events_day', 'irrigation_events', ['day'])

    op.create_table(
        'et_results',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('etf', sa.Float(), nullable=False),
        sa.Column('eta_mm', sa.Float(), nullable=False),
        sa.Column('kc_act', sa.Float(), nullable=False),
        sa.Column('source_mode', sa.String(length=32), nullable=False),
        sa.Column('confidence_score', sa.Float(), nullable=False),
        sa.Column('qa_flags', sa.String(length=256), nullable=True),
        sa.UniqueConstraint('field_id', 'day', name='uq_et_field_day'),
    )
    op.create_index('ix_et_results_field_id', 'et_results', ['field_id'])
    op.create_index('ix_et_results_day', 'et_results', ['day'])

    op.create_table(
        'water_balance_daily',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('dr_mm', sa.Float(), nullable=False),
        sa.Column('taw_mm', sa.Float(), nullable=False),
        sa.Column('raw_mm', sa.Float(), nullable=False),
        sa.Column('peff_mm', sa.Float(), nullable=False),
        sa.Column('ieff_mm', sa.Float(), nullable=False),
        sa.Column('stress_level', sa.String(length=20), nullable=False),
        sa.UniqueConstraint('field_id', 'day', name='uq_water_balance_field_day'),
    )
    op.create_index('ix_water_balance_daily_field_id', 'water_balance_daily', ['field_id'])
    op.create_index('ix_water_balance_daily_day', 'water_balance_daily', ['day'])

    op.create_table(
        'recommendations',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('recommended_mm', sa.Float(), nullable=False),
        sa.Column('suggested_date', sa.Date(), nullable=True),
        sa.Column('priority', sa.String(length=16), nullable=False),
        sa.Column('reason', sa.String(length=512), nullable=False),
        sa.Column('confidence_score', sa.Float(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()')),
    )
    op.create_index('ix_recommendations_field_id', 'recommendations', ['field_id'])
    op.create_index('ix_recommendations_day', 'recommendations', ['day'])


def downgrade() -> None:
    op.drop_index('ix_recommendations_day', table_name='recommendations')
    op.drop_index('ix_recommendations_field_id', table_name='recommendations')
    op.drop_table('recommendations')

    op.drop_index('ix_water_balance_daily_day', table_name='water_balance_daily')
    op.drop_index('ix_water_balance_daily_field_id', table_name='water_balance_daily')
    op.drop_table('water_balance_daily')

    op.drop_index('ix_et_results_day', table_name='et_results')
    op.drop_index('ix_et_results_field_id', table_name='et_results')
    op.drop_table('et_results')

    op.drop_index('ix_irrigation_events_day', table_name='irrigation_events')
    op.drop_index('ix_irrigation_events_field_id', table_name='irrigation_events')
    op.drop_table('irrigation_events')

    op.drop_index('ix_satellite_observations_sensor', table_name='satellite_observations')
    op.drop_index('ix_satellite_observations_day', table_name='satellite_observations')
    op.drop_index('ix_satellite_observations_field_id', table_name='satellite_observations')
    op.drop_table('satellite_observations')

    op.drop_index('ix_weather_daily_day', table_name='weather_daily')
    op.drop_index('ix_weather_daily_field_id', table_name='weather_daily')
    op.drop_table('weather_daily')

    op.drop_index('ix_fields_farm_id', table_name='fields')
    op.drop_index('ix_fields_name', table_name='fields')
    op.drop_table('fields')
