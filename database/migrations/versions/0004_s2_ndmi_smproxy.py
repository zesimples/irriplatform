"""add s2 ndmi and soil moisture proxy columns

Revision ID: 0004_s2_ndmi_smproxy
Revises: 0003_et_qc_uncertainty_fields
Create Date: 2026-03-10
"""

from alembic import op
import sqlalchemy as sa

revision = '0004_s2_ndmi_smproxy'
down_revision = '0003_et_qc_uncertainty_fields'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('satellite_observations', sa.Column('ndmi_p50', sa.Float(), nullable=True))
    op.add_column('satellite_observations', sa.Column('sm_proxy_p50', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('satellite_observations', 'sm_proxy_p50')
    op.drop_column('satellite_observations', 'ndmi_p50')
