"""Compatibility branch revision (user_preferences is owned by 20261203_0002).

Revision ID: 20261229_0002
Revises: 20261202_0001
Create Date: 2026-12-29
"""
from typing import Sequence, Union

revision: str = "20261229_0002"
down_revision: Union[str, None] = "20261202_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # No-op: table creation is handled solely by 20261203_0002_user_preferences.py.
    pass


def downgrade() -> None:
    # No-op: downgrade cleanup is handled by 20261203_0002_user_preferences.py.
    pass
