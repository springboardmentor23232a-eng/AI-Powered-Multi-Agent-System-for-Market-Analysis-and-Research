"""Initial schema for users, research tasks, agent results, sources, reports, and watchlist.

Revision ID: 20261202_0001
Revises:
Create Date: 2026-12-02
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "20261202_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("user_id", sa.String(length=36), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "research_tasks",
        sa.Column("task_id", sa.String(length=36), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=36),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(length=32), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("requested_period", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_research_tasks_user_id", "research_tasks", ["user_id"])
    op.create_index("ix_research_tasks_ticker", "research_tasks", ["ticker"])
    op.create_index(
        "ix_research_tasks_user_created", "research_tasks", ["user_id", "created_at"]
    )
    op.create_index(
        "ix_research_tasks_user_ticker", "research_tasks", ["user_id", "ticker"]
    )

    op.create_table(
        "agent_results",
        sa.Column("result_id", sa.String(length=36), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(length=36),
            sa.ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_name", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("output_json", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_results_task_id", "agent_results", ["task_id"])
    op.create_index(
        "ix_agent_results_task_agent", "agent_results", ["task_id", "agent_name"]
    )

    op.create_table(
        "source_documents",
        sa.Column("source_id", sa.String(length=36), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(length=36),
            sa.ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("source_url", sa.String(length=1024), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_source_documents_task_id", "source_documents", ["task_id"])
    op.create_index(
        "ix_source_documents_task_type", "source_documents", ["task_id", "source_type"]
    )

    op.create_table(
        "research_reports",
        sa.Column("report_id", sa.String(length=36), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(length=36),
            sa.ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("report_content", sa.JSON(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_research_reports_task_id", "research_reports", ["task_id"], unique=True)

    op.create_table(
        "saved_stocks",
        sa.Column("saved_stock_id", sa.String(length=36), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=36),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(length=32), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=True),
        sa.Column("company_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "ticker", name="uq_saved_stocks_user_ticker"),
    )
    op.create_index("ix_saved_stocks_user_id", "saved_stocks", ["user_id"])
    op.create_index("ix_saved_stocks_ticker", "saved_stocks", ["ticker"])
    op.create_index(
        "ix_saved_stocks_user_created", "saved_stocks", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("saved_stocks")
    op.drop_table("research_reports")
    op.drop_table("source_documents")
    op.drop_table("agent_results")
    op.drop_table("research_tasks")
    op.drop_table("users")
