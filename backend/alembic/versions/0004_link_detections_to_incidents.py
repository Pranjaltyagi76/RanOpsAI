"""Link detections to their incident and number the incidents of a run.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nothing wrote incidents before this revision, so the new column needs no default.
    op.add_column('incidents', sa.Column('number', sa.Integer(), nullable=False))
    op.create_unique_constraint(op.f('uq_incidents_run_id'), 'incidents', ['run_id', 'number'])
    # The unique constraint has its own index that starts with run_id.
    op.drop_index(op.f('ix_incidents_run_id'), table_name='incidents')
    op.add_column('detection_results', sa.Column('incident_id', sa.Uuid(), nullable=True))
    op.create_index(op.f('ix_detection_results_incident_id'), 'detection_results', ['incident_id'])
    op.create_foreign_key(
        op.f('fk_detection_results_incident_id_incidents'),
        'detection_results',
        'incidents',
        ['incident_id'],
        ['id'],
        ondelete='CASCADE',
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f('fk_detection_results_incident_id_incidents'), 'detection_results', type_='foreignkey'
    )
    op.drop_index(op.f('ix_detection_results_incident_id'), table_name='detection_results')
    op.drop_column('detection_results', 'incident_id')
    op.create_index(op.f('ix_incidents_run_id'), 'incidents', ['run_id'])
    op.drop_constraint(op.f('uq_incidents_run_id'), 'incidents', type_='unique')
    op.drop_column('incidents', 'number')
