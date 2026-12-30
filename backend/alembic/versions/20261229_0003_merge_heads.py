"""Merge user_preferences branch heads into a single Alembic head.

Revision ID: 20261229_0003
Revises: 20261203_0002, 20261229_0002
Create Date: 2026-12-29
"""
from typing import Sequence, Union

revision: str = "20261229_0003"
down_revision: Union[str, Sequence[str], None] = ("20261203_0002", "20261229_0002")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
