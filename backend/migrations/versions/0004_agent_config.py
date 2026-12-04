"""Add agent-specific forecast_horizon and news_lookback_days configuration to research_tasks."""
from alembic import op
from app.database import ensure_multi_agent_research_schema

revision = "0004_agent_config"
down_revision = "0003_multi_agent_research"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    ensure_multi_agent_research_schema(bind)


def downgrade():
    pass
