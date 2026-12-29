"""make users.email nullable and generalize otp challenges for email and sms

Revision ID: d4b7e1c9a205
Revises: c3a9b2f8d104
Create Date: 2026-12-29 18:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4b7e1c9a205'
down_revision: Union[str, Sequence[str], None] = 'c3a9b2f8d104'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Additive schema upgrade preserving all existing user accounts and OTP records."""
    op.alter_column(
        'users',
        'email',
        existing_type=sa.String(length=255),
        nullable=True,
    )

    op.add_column(
        'phone_otp_challenges',
        sa.Column('channel', sa.String(length=20), server_default='sms', nullable=False),
    )
    op.add_column(
        'phone_otp_challenges',
        sa.Column('target', sa.String(length=255), nullable=True),
    )
    op.alter_column(
        'phone_otp_challenges',
        'phone_number',
        existing_type=sa.String(length=20),
        nullable=True,
    )
    op.execute(
        "UPDATE phone_otp_challenges SET target = phone_number WHERE target IS NULL"
    )
    op.create_index(
        op.f('ix_phone_otp_challenges_channel'),
        'phone_otp_challenges',
        ['channel'],
        unique=False,
    )
    op.create_index(
        op.f('ix_phone_otp_challenges_target'),
        'phone_otp_challenges',
        ['target'],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_phone_otp_challenges_target'), table_name='phone_otp_challenges')
    op.drop_index(op.f('ix_phone_otp_challenges_channel'), table_name='phone_otp_challenges')
    op.drop_column('phone_otp_challenges', 'target')
    op.drop_column('phone_otp_challenges', 'channel')
