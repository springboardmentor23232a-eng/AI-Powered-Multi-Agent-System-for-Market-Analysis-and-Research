"""add research_tasks progress JSON

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'research_tasks',
        sa.Column('progress', sa.JSON(), nullable=True)
    )


def downgrade():
    op.drop_column('research_tasks', 'progress')
