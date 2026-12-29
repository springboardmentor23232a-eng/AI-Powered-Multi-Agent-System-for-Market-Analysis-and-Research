"""add user preferences and report provenance

Revision ID: 2f08d30fa09e
Revises: 87e3d8332157
Create Date: 2026-12-21 17:58:35.817233

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2f08d30fa09e'
down_revision: Union[str, Sequence[str], None] = '87e3d8332157'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema safely preserving all existing rows."""
    op.add_column('research_reports', sa.Column('supervisor_data', sa.JSON(), nullable=True))
    op.add_column('research_reports', sa.Column('data_source', sa.String(length=100), nullable=True))
    op.add_column('research_reports', sa.Column('data_fetched_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('research_sessions', sa.Column('analysis_period', sa.String(length=10), server_default='1y', nullable=False))
    op.add_column('users', sa.Column('default_market', sa.String(length=10), server_default='US', nullable=False))
    op.add_column('users', sa.Column('analysis_period', sa.String(length=10), server_default='1y', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'analysis_period')
    op.drop_column('users', 'default_market')
    op.drop_column('research_sessions', 'analysis_period')
    op.drop_column('research_reports', 'data_fetched_at')
    op.drop_column('research_reports', 'data_source')
    op.drop_column('research_reports', 'supervisor_data')
