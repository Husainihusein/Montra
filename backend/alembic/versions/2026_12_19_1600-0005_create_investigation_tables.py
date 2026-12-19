"""create investigations and investigation_findings tables

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-19 16:00:00

Two new tables for the investigation engine. Existing tables, including
metric_snapshots, are not touched. Downgrade drops only these two tables
(and so only investigation results).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, Sequence[str], None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'investigations',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('hostname', sa.String(length=255), nullable=False),
        sa.Column('scope', sa.String(length=16), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('overall_status', sa.String(length=16), nullable=False),
        sa.Column('window_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('window_end', sa.DateTime(timezone=True), nullable=False),
        sa.Column('requested_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('engine_version', sa.String(length=32), nullable=False),
        sa.Column('status_counts', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('evidence_summary', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_investigations_hostname_requested_at', 'investigations', ['hostname', 'requested_at'])
    op.create_table(
        'investigation_findings',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('investigation_id', sa.BigInteger(), nullable=False),
        sa.Column('rule_id', sa.String(length=64), nullable=False),
        sa.Column('rule_version', sa.Integer(), nullable=False),
        sa.Column('category', sa.String(length=16), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('observations', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('reasoning', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('evidence_refs', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('lesson_key', sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('investigation_id', 'rule_id', name='uq_investigation_findings_investigation_rule'),
    )
    op.create_index(
        'ix_investigation_findings_investigation_id', 'investigation_findings', ['investigation_id']
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_investigation_findings_investigation_id', table_name='investigation_findings')
    op.drop_table('investigation_findings')
    op.drop_index('ix_investigations_hostname_requested_at', table_name='investigations')
    op.drop_table('investigations')
