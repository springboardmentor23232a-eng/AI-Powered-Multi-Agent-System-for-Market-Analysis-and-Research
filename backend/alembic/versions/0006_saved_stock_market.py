"""add market column to saved_stocks

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa


revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("saved_stocks", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("market", sa.String(length=16), nullable=False, server_default="NSE")
        )
        batch_op.drop_constraint("uq_saved_user_ticker", type_="unique")
        batch_op.create_unique_constraint(
            "uq_saved_user_ticker_market", ["user_id", "ticker", "market"]
        )


def downgrade():
    conn = op.get_bind()
    dups = conn.execute(
        sa.text(
            "SELECT user_id, ticker, COUNT(*) AS cnt "
            "FROM saved_stocks GROUP BY user_id, ticker HAVING COUNT(*) > 1"
        )
    ).fetchall()
    if dups:
        raise RuntimeError(
            f"Refusing unsafe downgrade from 0006 to 0005: {len(dups)} user/ticker pair(s) "
            "exist across multiple markets in saved_stocks and would be lost."
        )

    with op.batch_alter_table("saved_stocks", schema=None) as batch_op:
        batch_op.drop_constraint("uq_saved_user_ticker_market", type_="unique")
        batch_op.create_unique_constraint("uq_saved_user_ticker", ["user_id", "ticker"])
        batch_op.drop_column("market")

