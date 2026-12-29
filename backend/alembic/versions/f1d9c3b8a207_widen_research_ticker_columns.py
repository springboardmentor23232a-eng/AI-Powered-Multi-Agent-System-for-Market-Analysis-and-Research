"""widen research ticker columns to 30 characters

Revision ID: f1d9c3b8a207
Revises: e5c8a2d4f106
Create Date: 2026-12-30 03:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1d9c3b8a207'
down_revision: Union[str, Sequence[str], None] = 'e5c8a2d4f106'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Ensure research_sessions.ticker and research_reports.ticker allow up to 30 chars (NSE tickers)."""
    op.alter_column(
        'research_sessions',
        'ticker',
        existing_type=sa.String(length=10),
        type_=sa.String(length=30),
        existing_nullable=False,
        nullable=False,
    )
    op.alter_column(
        'research_reports',
        'ticker',
        existing_type=sa.String(length=10),
        type_=sa.String(length=30),
        existing_nullable=False,
        nullable=False,
    )


def downgrade() -> None:
    """Downgrade ticker columns only if existing data fits within 10 characters."""
    op.alter_column(
        'research_reports',
        'ticker',
        existing_type=sa.String(length=30),
        type_=sa.String(length=10),
        existing_nullable=False,
        nullable=False,
    )
    op.alter_column(
        'research_sessions',
        'ticker',
        existing_type=sa.String(length=30),
        type_=sa.String(length=10),
        existing_nullable=False,
        nullable=False,
    )
