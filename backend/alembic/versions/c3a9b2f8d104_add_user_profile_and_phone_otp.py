"""add user profile fields and phone_otp_challenges

Revision ID: c3a9b2f8d104
Revises: f0c44d05371b
Create Date: 2026-12-29 17:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3a9b2f8d104'
down_revision: Union[str, Sequence[str], None] = 'f0c44d05371b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema safely preserving all existing users and records."""
    op.add_column('users', sa.Column('email_verified', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.add_column('users', sa.Column('country_code', sa.String(length=10), server_default='+91', nullable=False))
    op.add_column('users', sa.Column('phone_number', sa.String(length=20), nullable=True))
    op.add_column('users', sa.Column('phone_verified', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('users', sa.Column('avatar_type', sa.String(length=20), server_default='initials', nullable=False))
    op.add_column('users', sa.Column('avatar_url', sa.String(length=500), nullable=True))
    op.create_index(op.f('ix_users_phone_number'), 'users', ['phone_number'], unique=True)

    op.create_table(
        'phone_otp_challenges',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('phone_number', sa.String(length=20), nullable=False),
        sa.Column('purpose', sa.String(length=30), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('otp_hash', sa.String(length=64), nullable=False),
        sa.Column('otp_salt', sa.String(length=32), nullable=False),
        sa.Column('attempt_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('max_attempts', sa.Integer(), server_default='5', nullable=False),
        sa.Column('resend_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_sent_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('consumed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_phone_otp_challenges_id'), 'phone_otp_challenges', ['id'], unique=False)
    op.create_index(op.f('ix_phone_otp_challenges_phone_number'), 'phone_otp_challenges', ['phone_number'], unique=False)
    op.create_index(op.f('ix_phone_otp_challenges_purpose'), 'phone_otp_challenges', ['purpose'], unique=False)
    op.create_index(op.f('ix_phone_otp_challenges_user_id'), 'phone_otp_challenges', ['user_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_phone_otp_challenges_user_id'), table_name='phone_otp_challenges')
    op.drop_index(op.f('ix_phone_otp_challenges_purpose'), table_name='phone_otp_challenges')
    op.drop_index(op.f('ix_phone_otp_challenges_phone_number'), table_name='phone_otp_challenges')
    op.drop_index(op.f('ix_phone_otp_challenges_id'), table_name='phone_otp_challenges')
    op.drop_table('phone_otp_challenges')

    op.drop_index(op.f('ix_users_phone_number'), table_name='users')
    op.drop_column('users', 'avatar_url')
    op.drop_column('users', 'avatar_type')
    op.drop_column('users', 'phone_verified')
    op.drop_column('users', 'phone_number')
    op.drop_column('users', 'country_code')
    op.drop_column('users', 'email_verified')
