"""add layer registry and trust-oriented storage

Revision ID: 0008_layer_registry_and_trust
Revises: 0007_hybrid_eta_metadata_fields
Create Date: 2026-03-16
"""

from alembic import op
import sqlalchemy as sa


revision = '0008_layer_registry_and_trust'
down_revision = '0007_hybrid_eta_metadata_fields'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'layer_definitions',
        sa.Column('layer_key', sa.String(length=64), primary_key=True),
        sa.Column('display_name', sa.String(length=128), nullable=False),
        sa.Column('unit', sa.String(length=32), nullable=False),
        sa.Column('trust_classification', sa.String(length=32), nullable=False),
        sa.Column('category', sa.String(length=64), nullable=False),
        sa.Column('source_type', sa.String(length=64), nullable=False),
        sa.Column('temporal_resolution', sa.String(length=32), nullable=False),
        sa.Column('spatial_mode', sa.String(length=32), nullable=False),
        sa.Column('supports_raster', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('supports_field_values', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('provider_or_model', sa.String(length=128), nullable=False),
        sa.Column('confidence_enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('experimental_flag', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('legend_style', sa.String(length=64), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
    )
    op.create_index('ix_layer_definitions_trust_classification', 'layer_definitions', ['trust_classification'])

    op.create_table(
        'layer_runs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('layer_key', sa.String(length=64), sa.ForeignKey('layer_definitions.layer_key'), nullable=False),
        sa.Column('field_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(length=32), nullable=False),
        sa.Column('triggered_by', sa.String(length=64), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
    )
    op.create_index('ix_layer_runs_layer_key', 'layer_runs', ['layer_key'])
    op.create_index('ix_layer_runs_field_id', 'layer_runs', ['field_id'])
    op.create_index('ix_layer_runs_status', 'layer_runs', ['status'])

    op.create_table(
        'field_layer_timeseries',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('layer_key', sa.String(length=64), sa.ForeignKey('layer_definitions.layer_key'), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('value', sa.Float(), nullable=True),
        sa.Column('unit', sa.String(length=32), nullable=False),
        sa.Column('trust_classification', sa.String(length=32), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=True),
        sa.Column('quality_flags', sa.Text(), nullable=True),
        sa.Column('provenance', sa.Text(), nullable=True),
        sa.Column('run_id', sa.Integer(), sa.ForeignKey('layer_runs.id'), nullable=True),
        sa.UniqueConstraint('field_id', 'layer_key', 'timestamp', name='uq_field_layer_ts'),
    )
    op.create_index('ix_field_layer_timeseries_field_id', 'field_layer_timeseries', ['field_id'])
    op.create_index('ix_field_layer_timeseries_layer_key', 'field_layer_timeseries', ['layer_key'])
    op.create_index('ix_field_layer_timeseries_timestamp', 'field_layer_timeseries', ['timestamp'])
    op.create_index('ix_field_layer_timeseries_trust_classification', 'field_layer_timeseries', ['trust_classification'])
    op.create_index('ix_field_layer_timeseries_run_id', 'field_layer_timeseries', ['run_id'])

    op.create_table(
        'field_layer_current',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('field_id', sa.Integer(), nullable=False),
        sa.Column('layer_key', sa.String(length=64), sa.ForeignKey('layer_definitions.layer_key'), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('value', sa.Float(), nullable=True),
        sa.Column('unit', sa.String(length=32), nullable=False),
        sa.Column('trust_classification', sa.String(length=32), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=True),
        sa.Column('quality_flags', sa.Text(), nullable=True),
        sa.Column('provenance', sa.Text(), nullable=True),
        sa.Column('run_id', sa.Integer(), sa.ForeignKey('layer_runs.id'), nullable=True),
        sa.UniqueConstraint('field_id', 'layer_key', name='uq_field_layer_current'),
    )
    op.create_index('ix_field_layer_current_field_id', 'field_layer_current', ['field_id'])
    op.create_index('ix_field_layer_current_layer_key', 'field_layer_current', ['layer_key'])
    op.create_index('ix_field_layer_current_timestamp', 'field_layer_current', ['timestamp'])

    op.create_table(
        'raster_assets',
        sa.Column('asset_id', sa.String(length=128), primary_key=True),
        sa.Column('layer_key', sa.String(length=64), sa.ForeignKey('layer_definitions.layer_key'), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('storage_uri', sa.Text(), nullable=False),
        sa.Column('resolution', sa.Float(), nullable=True),
        sa.Column('bounds', sa.Text(), nullable=True),
        sa.Column('band_metadata', sa.Text(), nullable=True),
        sa.Column('style_key', sa.String(length=64), nullable=True),
        sa.Column('status', sa.String(length=32), nullable=False),
    )
    op.create_index('ix_raster_assets_layer_key', 'raster_assets', ['layer_key'])
    op.create_index('ix_raster_assets_timestamp', 'raster_assets', ['timestamp'])

    op.create_table(
        'layer_quality_flags',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('layer_key', sa.String(length=64), sa.ForeignKey('layer_definitions.layer_key'), nullable=False),
        sa.Column('field_id', sa.Integer(), nullable=True),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('flag_code', sa.String(length=64), nullable=False),
        sa.Column('severity', sa.String(length=16), nullable=False),
        sa.Column('details', sa.Text(), nullable=True),
        sa.Column('run_id', sa.Integer(), sa.ForeignKey('layer_runs.id'), nullable=True),
    )
    op.create_index('ix_layer_quality_flags_layer_key', 'layer_quality_flags', ['layer_key'])
    op.create_index('ix_layer_quality_flags_field_id', 'layer_quality_flags', ['field_id'])
    op.create_index('ix_layer_quality_flags_timestamp', 'layer_quality_flags', ['timestamp'])

    op.create_table(
        'layer_provenance',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('layer_key', sa.String(length=64), sa.ForeignKey('layer_definitions.layer_key'), nullable=False),
        sa.Column('field_id', sa.Integer(), nullable=True),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('source_name', sa.String(length=128), nullable=False),
        sa.Column('source_mode', sa.String(length=64), nullable=True),
        sa.Column('source_ref', sa.Text(), nullable=True),
        sa.Column('metadata_json', sa.Text(), nullable=True),
        sa.Column('run_id', sa.Integer(), sa.ForeignKey('layer_runs.id'), nullable=True),
    )
    op.create_index('ix_layer_provenance_layer_key', 'layer_provenance', ['layer_key'])
    op.create_index('ix_layer_provenance_field_id', 'layer_provenance', ['field_id'])
    op.create_index('ix_layer_provenance_timestamp', 'layer_provenance', ['timestamp'])


def downgrade() -> None:
    op.drop_index('ix_layer_provenance_timestamp', table_name='layer_provenance')
    op.drop_index('ix_layer_provenance_field_id', table_name='layer_provenance')
    op.drop_index('ix_layer_provenance_layer_key', table_name='layer_provenance')
    op.drop_table('layer_provenance')

    op.drop_index('ix_layer_quality_flags_timestamp', table_name='layer_quality_flags')
    op.drop_index('ix_layer_quality_flags_field_id', table_name='layer_quality_flags')
    op.drop_index('ix_layer_quality_flags_layer_key', table_name='layer_quality_flags')
    op.drop_table('layer_quality_flags')

    op.drop_index('ix_raster_assets_timestamp', table_name='raster_assets')
    op.drop_index('ix_raster_assets_layer_key', table_name='raster_assets')
    op.drop_table('raster_assets')

    op.drop_index('ix_field_layer_current_timestamp', table_name='field_layer_current')
    op.drop_index('ix_field_layer_current_layer_key', table_name='field_layer_current')
    op.drop_index('ix_field_layer_current_field_id', table_name='field_layer_current')
    op.drop_table('field_layer_current')

    op.drop_index('ix_field_layer_timeseries_run_id', table_name='field_layer_timeseries')
    op.drop_index('ix_field_layer_timeseries_trust_classification', table_name='field_layer_timeseries')
    op.drop_index('ix_field_layer_timeseries_timestamp', table_name='field_layer_timeseries')
    op.drop_index('ix_field_layer_timeseries_layer_key', table_name='field_layer_timeseries')
    op.drop_index('ix_field_layer_timeseries_field_id', table_name='field_layer_timeseries')
    op.drop_table('field_layer_timeseries')

    op.drop_index('ix_layer_runs_status', table_name='layer_runs')
    op.drop_index('ix_layer_runs_field_id', table_name='layer_runs')
    op.drop_index('ix_layer_runs_layer_key', table_name='layer_runs')
    op.drop_table('layer_runs')

    op.drop_index('ix_layer_definitions_trust_classification', table_name='layer_definitions')
    op.drop_table('layer_definitions')
