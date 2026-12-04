"""Add per-agent execution tracking for Multi-Agent Research sessions."""
from alembic import op
from app.database import Base, ensure_multi_agent_research_schema
from app import models

revision = "0003_multi_agent_research"
down_revision = "0002_multiple_watchlists"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    ensure_multi_agent_research_schema(bind)


def downgrade():
    bind = op.get_bind()
    models.ResearchAgentExecution.__table__.drop(bind=bind, checkfirst=True)
