"""add richer metric fields to metric_snapshots

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-19 14:00:00

Adds 21 nullable columns for the evidence the investigation engine needs:
CPU load and time breakdown, swap usage and activity, disk I/O and inodes,
and per-interface network errors/drops (JSONB).

Every column is nullable with no default. In PostgreSQL 11+ that only
changes the table definition: existing rows are not rewritten and simply
read as NULL ("not available"). Older agents keep working because the API
treats these fields as optional. Downgrade drops only these columns.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = 'metric_snapshots'

NEW_COLUMNS = [
    # CPU
    ('load_1', sa.Float()),
    ('load_5', sa.Float()),
    ('load_15', sa.Float()),
    ('cpu_user_percent', sa.Float()),
    ('cpu_system_percent', sa.Float()),
    ('cpu_iowait_percent', sa.Float()),
    ('cpu_steal_percent', sa.Float()),
    # Memory
    ('swap_total_gb', sa.Float()),
    ('swap_used_gb', sa.Float()),
    ('swap_usage_percent', sa.Float()),
    ('swap_in_mb_s', sa.Float()),
    ('swap_out_mb_s', sa.Float()),
    # Disk
    ('disk_device', sa.String(length=255)),
    ('disk_read_mb_s', sa.Float()),
    ('disk_write_mb_s', sa.Float()),
    ('disk_read_iops', sa.Float()),
    ('disk_write_iops', sa.Float()),
    ('disk_inodes_total', sa.BigInteger()),
    ('disk_inodes_used', sa.BigInteger()),
    ('disk_inodes_usage_percent', sa.Float()),
    # Network
    ('network_interfaces', postgresql.JSONB(astext_type=sa.Text())),
]


def upgrade() -> None:
    """Upgrade schema."""
    for name, column_type in NEW_COLUMNS:
        op.add_column(TABLE, sa.Column(name, column_type, nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    for name, _ in reversed(NEW_COLUMNS):
        op.drop_column(TABLE, name)
