"""create servers table

Revision ID: 0001
Revises:
Create Date: 2026-12-18 10:58:58

Written by hand to match the `servers` table that existed before Alembic was
introduced. Databases that already have that table are stamped at this
revision (`alembic stamp 0001`) instead of running it.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('servers',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('hostname', sa.String(length=255), nullable=False),
    sa.Column('ip_address', sa.String(length=45), nullable=True),
    sa.Column('operating_system', sa.String(length=100), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
    sa.PrimaryKeyConstraint('id', name='servers_pkey')
    )


def downgrade() -> None:
    """Downgrade schema."""
    # WARNING: on a database whose servers table predates Alembic, this deletes
    # that pre-existing data. Never downgrade below 0001 there.
    op.drop_table('servers')
