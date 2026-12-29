"""add optional professional profile fields to users

Revision ID: e5c8a2d4f106
Revises: d4b7e1c9a205
Create Date: 2026-12-29 18:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5c8a2d4f106'
down_revision: Union[str, Sequence[str], None] = 'd4b7e1c9a205'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive upgrade preserving all existing accounts, avatars, and research history."""
    op.add_column('users', sa.Column('professional_title', sa.String(length=120), nullable=True))
    op.add_column('users', sa.Column('organization', sa.String(length=120), nullable=True))
    op.add_column('users', sa.Column('location', sa.String(length=120), nullable=True))
    op.add_column('users', sa.Column('bio', sa.String(length=500), nullable=True))
    op.add_column('users', sa.Column('interests', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'interests')
    op.drop_column('users', 'bio')
    op.drop_column('users', 'location')
    op.drop_column('users', 'organization')
    op.drop_column('users', 'professional_title')
