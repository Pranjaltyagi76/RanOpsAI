"""Add the state and settings of a run's detection job.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('simulation_runs', sa.Column('detection_status', sa.Text(), nullable=True))
    op.add_column(
        'simulation_runs', sa.Column('detected_at', sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        'simulation_runs',
        sa.Column('detector_config', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_check_constraint(
        op.f('ck_simulation_runs_detection_status'),
        'simulation_runs',
        "detection_status IN ('queued', 'running', 'completed', 'failed')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f('ck_simulation_runs_detection_status'), 'simulation_runs', type_='check'
    )
    op.drop_column('simulation_runs', 'detector_config')
    op.drop_column('simulation_runs', 'detected_at')
    op.drop_column('simulation_runs', 'detection_status')
