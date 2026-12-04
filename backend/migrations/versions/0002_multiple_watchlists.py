"""Support multiple named watchlists per user."""
from alembic import op
from app.database import Base, ensure_multi_watchlist_schema
from app import models

revision = "0002_multiple_watchlists"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    ensure_multi_watchlist_schema(bind)


def downgrade():
    bind = op.get_bind()
    op.drop_constraint("uq_watchlist_ticker_market", "saved_stocks", type_="unique")
    op.drop_column("saved_stocks", "watchlist_id")
    models.Watchlist.__table__.drop(bind=bind, checkfirst=True)
