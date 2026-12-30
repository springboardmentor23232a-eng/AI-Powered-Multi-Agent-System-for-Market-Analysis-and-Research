"""Per-user research preferences (preferred market, analysis period, default ticker).

Revision ID: 20261203_0002
Revises: 20261202_0001
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "20261203_0002"
down_revision: Union[str, None] = "20261202_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("user_preferences"):
        op.create_table(
            "user_preferences",
            sa.Column("preference_id", sa.String(length=36), primary_key=True),
            sa.Column(
                "user_id",
                sa.String(length=36),
                sa.ForeignKey("users.user_id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("preferred_market", sa.String(length=16), nullable=False),
            sa.Column("preferred_analysis_period", sa.String(length=16), nullable=False),
            sa.Column("default_ticker", sa.String(length=32), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    existing_indexes = {idx["name"] for idx in inspector.get_indexes("user_preferences")}
    if "ix_user_preferences_user_id" not in existing_indexes:
        op.create_index("ix_user_preferences_user_id", "user_preferences", ["user_id"], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("user_preferences"):
        return
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("user_preferences")}
    if "ix_user_preferences_user_id" in existing_indexes:
        op.drop_index("ix_user_preferences_user_id", table_name="user_preferences")
    op.drop_table("user_preferences")
