"""Create application tables (public) and hidden evaluation tables (evaluation schema).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute('CREATE SCHEMA IF NOT EXISTS evaluation')
    op.create_table('ai_usage',
    sa.Column('usage_date', sa.Date(), nullable=False),
    sa.Column('provider', sa.Text(), nullable=False),
    sa.Column('request_count', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('usage_date', 'provider', name=op.f('pk_ai_usage'))
    )
    op.create_table('benchmark_runs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('scenario_suite_version', sa.Text(), nullable=False),
    sa.Column('configuration', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('aggregate_metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('is_showcase', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('queued', 'running', 'completed', 'failed')", name=op.f('ck_benchmark_runs_status')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_benchmark_runs'))
    )
    op.create_table('runbooks',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('fault_type', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_runbooks')),
    sa.UniqueConstraint('fault_type', 'version', name=op.f('uq_runbooks_fault_type'))
    )
    op.create_table('scenario_definitions',
    sa.Column('id', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('fault_type', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('severity_options', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('target_requirements', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('scenario_version', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_scenario_definitions'))
    )
    op.create_table('topologies',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('key', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_topologies')),
    sa.UniqueConstraint('key', name=op.f('uq_topologies_key'))
    )
    op.create_table('benchmark_case_results',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('benchmark_id', sa.Uuid(), nullable=False),
    sa.Column('scenario_id', sa.Text(), nullable=False),
    sa.Column('seed', sa.BigInteger(), nullable=False),
    sa.Column('detector_version', sa.Text(), nullable=False),
    sa.Column('agent_version', sa.Text(), nullable=False),
    sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['benchmark_id'], ['benchmark_runs.id'], name=op.f('fk_benchmark_case_results_benchmark_id_benchmark_runs'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['scenario_id'], ['scenario_definitions.id'], name=op.f('fk_benchmark_case_results_scenario_id_scenario_definitions')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_benchmark_case_results'))
    )
    op.create_index(op.f('ix_benchmark_case_results_benchmark_id'), 'benchmark_case_results', ['benchmark_id'], unique=False)
    op.create_table('scenario_hidden',
    sa.Column('scenario_id', sa.Text(), nullable=False),
    sa.Column('injection_template', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('root_cause', sa.Text(), nullable=False),
    sa.Column('expected_symptoms', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('expected_checks', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['scenario_id'], ['scenario_definitions.id'], name=op.f('fk_scenario_hidden_scenario_id_scenario_definitions'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('scenario_id', name=op.f('pk_scenario_hidden')),
    schema='evaluation'
    )
    op.create_table('network_components',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('topology_id', sa.Uuid(), nullable=False),
    sa.Column('component_key', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('component_type', sa.Text(), nullable=False),
    sa.Column('link_type', sa.Text(), nullable=True),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("(component_type = 'transport_link') = (link_type IS NOT NULL)", name=op.f('ck_network_components_link_type_only_on_links')),
    sa.CheckConstraint("component_type IN ('core', 'transport_link', 'cu', 'du', 'ru', 'cell', 'ue_group')", name=op.f('ck_network_components_component_type')),
    sa.CheckConstraint("link_type IN ('backhaul', 'midhaul', 'fronthaul')", name=op.f('ck_network_components_link_type')),
    sa.ForeignKeyConstraint(['topology_id'], ['topologies.id'], name=op.f('fk_network_components_topology_id_topologies'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_network_components')),
    sa.UniqueConstraint('topology_id', 'component_key', name=op.f('uq_network_components_topology_id'))
    )
    op.create_table('simulation_runs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('topology_id', sa.Uuid(), nullable=False),
    sa.Column('label', sa.Text(), nullable=False),
    sa.Column('is_mystery', sa.Boolean(), nullable=False),
    sa.Column('is_showcase', sa.Boolean(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('stage', sa.Text(), nullable=True),
    sa.Column('random_seed', sa.BigInteger(), nullable=False),
    sa.Column('simulator_version', sa.Text(), nullable=False),
    sa.Column('run_parameters', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('queued', 'running', 'completed', 'failed')", name=op.f('ck_simulation_runs_status')),
    sa.ForeignKeyConstraint(['topology_id'], ['topologies.id'], name=op.f('fk_simulation_runs_topology_id_topologies')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_simulation_runs'))
    )
    op.create_index(op.f('ix_simulation_runs_expires_at'), 'simulation_runs', ['expires_at'], unique=False)
    op.create_index(op.f('ix_simulation_runs_topology_id'), 'simulation_runs', ['topology_id'], unique=False)
    op.create_table('detection_results',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('run_id', sa.Uuid(), nullable=False),
    sa.Column('component_id', sa.Uuid(), nullable=False),
    sa.Column('metric_name', sa.Text(), nullable=False),
    sa.Column('detector_name', sa.Text(), nullable=False),
    sa.Column('detector_version', sa.Text(), nullable=False),
    sa.Column('window_start', sa.Integer(), nullable=False),
    sa.Column('window_end', sa.Integer(), nullable=False),
    sa.Column('anomaly_score', sa.Float(), nullable=False),
    sa.Column('is_anomaly', sa.Boolean(), nullable=False),
    sa.Column('evidence', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint('window_end >= window_start', name=op.f('ck_detection_results_window_order')),
    sa.ForeignKeyConstraint(['component_id'], ['network_components.id'], name=op.f('fk_detection_results_component_id_network_components')),
    sa.ForeignKeyConstraint(['run_id'], ['simulation_runs.id'], name=op.f('fk_detection_results_run_id_simulation_runs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_detection_results'))
    )
    op.create_index(op.f('ix_detection_results_run_id'), 'detection_results', ['run_id', 'component_id'], unique=False)
    op.create_table('run_fault_configs',
    sa.Column('run_id', sa.Uuid(), nullable=False),
    sa.Column('scenario_id', sa.Text(), nullable=False),
    sa.Column('target_component_key', sa.Text(), nullable=False),
    sa.Column('severity', sa.Text(), nullable=False),
    sa.Column('fault_start', sa.Integer(), nullable=False),
    sa.Column('fault_end', sa.Integer(), nullable=False),
    sa.Column('injection_parameters', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint("severity IN ('low', 'medium', 'high')", name=op.f('ck_run_fault_configs_severity')),
    sa.CheckConstraint('fault_end > fault_start', name=op.f('ck_run_fault_configs_window_order')),
    sa.ForeignKeyConstraint(['run_id'], ['simulation_runs.id'], name=op.f('fk_run_fault_configs_run_id_simulation_runs'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['scenario_id'], ['scenario_definitions.id'], name=op.f('fk_run_fault_configs_scenario_id_scenario_definitions')),
    sa.PrimaryKeyConstraint('run_id', name=op.f('pk_run_fault_configs')),
    schema='evaluation'
    )
    op.create_table('scenario_ground_truth',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('run_id', sa.Uuid(), nullable=False),
    sa.Column('scenario_id', sa.Text(), nullable=False),
    sa.Column('root_cause', sa.Text(), nullable=False),
    sa.Column('affected_component_keys', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('expected_symptoms', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('expected_checks', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.ForeignKeyConstraint(['run_id'], ['simulation_runs.id'], name=op.f('fk_scenario_ground_truth_run_id_simulation_runs'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['scenario_id'], ['scenario_definitions.id'], name=op.f('fk_scenario_ground_truth_scenario_id_scenario_definitions')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_scenario_ground_truth')),
    sa.UniqueConstraint('run_id', name=op.f('uq_scenario_ground_truth_run_id')),
    schema='evaluation'
    )
    op.create_table('incidents',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('run_id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('severity', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('component_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('summary', sa.Text(), nullable=True),
    sa.CheckConstraint("severity IN ('low', 'medium', 'high', 'critical')", name=op.f('ck_incidents_severity')),
    sa.CheckConstraint("status IN ('open', 'investigating', 'resolved')", name=op.f('ck_incidents_status')),
    sa.ForeignKeyConstraint(['run_id'], ['simulation_runs.id'], name=op.f('fk_incidents_run_id_simulation_runs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_incidents'))
    )
    op.create_index(op.f('ix_incidents_run_id'), 'incidents', ['run_id'], unique=False)
    op.create_index(op.f('ix_incidents_severity'), 'incidents', ['severity', 'status'], unique=False)
    op.create_table('telemetry_series',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('run_id', sa.Uuid(), nullable=False),
    sa.Column('component_id', sa.Uuid(), nullable=False),
    sa.Column('metric_name', sa.Text(), nullable=False),
    sa.Column('start_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('interval_seconds', sa.Integer(), nullable=False),
    sa.Column('values', postgresql.ARRAY(sa.REAL()), nullable=False),
    sa.CheckConstraint('interval_seconds > 0', name=op.f('ck_telemetry_series_interval_positive')),
    sa.ForeignKeyConstraint(['component_id'], ['network_components.id'], name=op.f('fk_telemetry_series_component_id_network_components')),
    sa.ForeignKeyConstraint(['run_id'], ['simulation_runs.id'], name=op.f('fk_telemetry_series_run_id_simulation_runs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_telemetry_series')),
    sa.UniqueConstraint('run_id', 'component_id', 'metric_name', name=op.f('uq_telemetry_series_run_id'))
    )
    op.create_table('topology_edges',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('topology_id', sa.Uuid(), nullable=False),
    sa.Column('source_component_id', sa.Uuid(), nullable=False),
    sa.Column('target_component_id', sa.Uuid(), nullable=False),
    sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.CheckConstraint('source_component_id <> target_component_id', name=op.f('ck_topology_edges_no_self_loop')),
    sa.ForeignKeyConstraint(['source_component_id'], ['network_components.id'], name=op.f('fk_topology_edges_source_component_id_network_components'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['target_component_id'], ['network_components.id'], name=op.f('fk_topology_edges_target_component_id_network_components'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['topology_id'], ['topologies.id'], name=op.f('fk_topology_edges_topology_id_topologies'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_topology_edges')),
    sa.UniqueConstraint('topology_id', 'source_component_id', 'target_component_id', name=op.f('uq_topology_edges_topology_id'))
    )
    op.create_table('investigations',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('incident_id', sa.Uuid(), nullable=False),
    sa.Column('agent_version', sa.Text(), nullable=False),
    sa.Column('provider', sa.Text(), nullable=False),
    sa.Column('is_fallback', sa.Boolean(), nullable=False),
    sa.Column('diagnosis', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('confidence', sa.Float(), nullable=False),
    sa.Column('abstained', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('confidence BETWEEN 0 AND 1', name=op.f('ck_investigations_confidence_range')),
    sa.ForeignKeyConstraint(['incident_id'], ['incidents.id'], name=op.f('fk_investigations_incident_id_incidents'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_investigations')),
    sa.UniqueConstraint('incident_id', 'agent_version', 'provider', name=op.f('uq_investigations_incident_id'))
    )
    op.create_table('evaluation_results',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('run_id', sa.Uuid(), nullable=False),
    sa.Column('investigation_id', sa.Uuid(), nullable=True),
    sa.Column('benchmark_version', sa.Text(), nullable=True),
    sa.Column('metrics', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['investigation_id'], ['investigations.id'], name=op.f('fk_evaluation_results_investigation_id_investigations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['run_id'], ['simulation_runs.id'], name=op.f('fk_evaluation_results_run_id_simulation_runs'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_evaluation_results'))
    )
    op.create_index(op.f('ix_evaluation_results_run_id'), 'evaluation_results', ['run_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_evaluation_results_run_id'), table_name='evaluation_results')
    op.drop_table('evaluation_results')
    op.drop_table('investigations')
    op.drop_table('topology_edges')
    op.drop_table('telemetry_series')
    op.drop_index(op.f('ix_incidents_severity'), table_name='incidents')
    op.drop_index(op.f('ix_incidents_run_id'), table_name='incidents')
    op.drop_table('incidents')
    op.drop_table('scenario_ground_truth', schema='evaluation')
    op.drop_table('run_fault_configs', schema='evaluation')
    op.drop_index(op.f('ix_detection_results_run_id'), table_name='detection_results')
    op.drop_table('detection_results')
    op.drop_index(op.f('ix_simulation_runs_topology_id'), table_name='simulation_runs')
    op.drop_index(op.f('ix_simulation_runs_expires_at'), table_name='simulation_runs')
    op.drop_table('simulation_runs')
    op.drop_table('network_components')
    op.drop_table('scenario_hidden', schema='evaluation')
    op.drop_index(op.f('ix_benchmark_case_results_benchmark_id'), table_name='benchmark_case_results')
    op.drop_table('benchmark_case_results')
    op.drop_table('topologies')
    op.drop_table('scenario_definitions')
    op.drop_table('runbooks')
    op.drop_table('benchmark_runs')
    op.drop_table('ai_usage')
    op.execute('DROP SCHEMA IF EXISTS evaluation')
