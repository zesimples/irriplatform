"""persist weather ET0 provenance fields

Revision ID: 0005_weather_et0_provenance
Revises: 0004_s2_ndmi_smproxy
Create Date: 2026-03-11
"""

from alembic import op
import sqlalchemy as sa


revision = '0005_weather_et0_provenance'
down_revision = '0004_s2_ndmi_smproxy'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('weather_daily', sa.Column('et0_source', sa.String(length=32), nullable=False, server_default='missing'))
    op.add_column('weather_daily', sa.Column('fao56_et0_mm', sa.Float(), nullable=True))
    op.add_column('weather_daily', sa.Column('provider_et0_mm', sa.Float(), nullable=True))
    op.add_column('weather_daily', sa.Column('elevation_m', sa.Float(), nullable=True))

    op.alter_column('weather_daily', 'et0_source', server_default=None)


def downgrade() -> None:
    op.drop_column('weather_daily', 'elevation_m')
    op.drop_column('weather_daily', 'provider_et0_mm')
    op.drop_column('weather_daily', 'fao56_et0_mm')
    op.drop_column('weather_daily', 'et0_source')
