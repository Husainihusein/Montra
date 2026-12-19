"""index metric_snapshots by hostname and timestamp

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-19 12:00:00

Every history query (and, later, every investigation window) filters by
hostname and orders by timestamp. Without this index PostgreSQL reads the
whole table. PostgreSQL can scan a B-tree index backwards, so one ascending
index also serves ORDER BY timestamp DESC.

Only adds or drops this one index; no table data is changed.
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = 'ix_metric_snapshots_hostname_timestamp'


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(INDEX_NAME, 'metric_snapshots', ['hostname', 'timestamp'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(INDEX_NAME, table_name='metric_snapshots')
