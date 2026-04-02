"""add et qc/uncertainty fields

Revision ID: 0003_et_qc_uncertainty_fields
Revises: 0002_landsat_anchor_columns
Create Date: 2026-03-10
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '0003_et_qc_uncertainty_fields'
down_revision = '0002_landsat_anchor_columns'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('et_results', sa.Column('confidence_score_raw', sa.Float(), nullable=False, server_default='50'))
    op.add_column('et_results', sa.Column('uncertainty_penalty', sa.Float(), nullable=False, server_default='0'))
    op.add_column('et_results', sa.Column('qa_status', sa.String(length=16), nullable=False, server_default='ok'))

    op.alter_column('et_results', 'confidence_score_raw', server_default=None)
    op.alter_column('et_results', 'uncertainty_penalty', server_default=None)
    op.alter_column('et_results', 'qa_status', server_default=None)


def downgrade() -> None:
    op.drop_column('et_results', 'qa_status')
    op.drop_column('et_results', 'uncertainty_penalty')
    op.drop_column('et_results', 'confidence_score_raw')
