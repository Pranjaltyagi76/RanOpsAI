"""One evaluation per run and detection, a benchmark baseline, and complete benchmark cases.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0005'
down_revision: str | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nothing wrote these three tables before this revision, so new columns need no defaults.
    op.alter_column(
        'evaluation_results', 'benchmark_version', new_column_name='scoring_version', nullable=False
    )
    op.add_column(
        'evaluation_results', sa.Column('detected_at', sa.DateTime(timezone=True), nullable=False)
    )
    op.drop_index(op.f('ix_evaluation_results_run_id'), table_name='evaluation_results')
    op.create_unique_constraint(
        op.f('uq_evaluation_results_run_id'), 'evaluation_results', ['run_id']
    )

    op.add_column('benchmark_runs', sa.Column('is_baseline', sa.Boolean(), nullable=False))
    op.add_column('benchmark_runs', sa.Column('error', sa.Text(), nullable=True))

    for name in ('topology_key', 'target_component_key', 'severity'):
        op.add_column('benchmark_case_results', sa.Column(name, sa.Text(), nullable=False))
    op.create_check_constraint(
        op.f('ck_benchmark_case_results_severity'),
        'benchmark_case_results',
        "severity IN ('low', 'medium', 'high')",
    )
    # The unique constraint has its own index that starts with benchmark_id.
    op.drop_index(op.f('ix_benchmark_case_results_benchmark_id'), table_name='benchmark_case_results')
    op.create_unique_constraint(
        op.f('uq_benchmark_case_results_benchmark_id'),
        'benchmark_case_results',
        ['benchmark_id', 'scenario_id', 'topology_key', 'seed'],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f('uq_benchmark_case_results_benchmark_id'), 'benchmark_case_results', type_='unique'
    )
    op.create_index(
        op.f('ix_benchmark_case_results_benchmark_id'), 'benchmark_case_results', ['benchmark_id']
    )
    op.drop_constraint(
        op.f('ck_benchmark_case_results_severity'), 'benchmark_case_results', type_='check'
    )
    for name in ('severity', 'target_component_key', 'topology_key'):
        op.drop_column('benchmark_case_results', name)

    op.drop_column('benchmark_runs', 'error')
    op.drop_column('benchmark_runs', 'is_baseline')

    op.drop_constraint(
        op.f('uq_evaluation_results_run_id'), 'evaluation_results', type_='unique'
    )
    op.create_index(op.f('ix_evaluation_results_run_id'), 'evaluation_results', ['run_id'])
    op.drop_column('evaluation_results', 'detected_at')
    op.alter_column(
        'evaluation_results', 'scoring_version', new_column_name='benchmark_version', nullable=True
    )
