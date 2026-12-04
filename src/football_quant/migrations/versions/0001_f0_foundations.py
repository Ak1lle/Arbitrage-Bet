"""F0 foundations

Revision ID: 0001_f0
Revises: 
Create Date: 2026-12-04

Schema F0 (DATA_MODEL v0.2.1): riferimento, ingestione, registro dei fatti, fatti, lineage, lease,
segnali e outbox (solo schema). Include trigger append-only, trigger di fencing e le transizioni
ammesse dei segnali.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

import football_quant.db.types
from football_quant.core.enums import ALLOWED_SIGNAL_TRANSITIONS
from football_quant.db import ddl

# Tabelle append-only al momento di questa revisione (congelate qui: non dipendono dai modelli).
APPEND_ONLY_TABLES = (
    "fact_registry", "event_state_fact", "odds_quote_fact", "result_fact",
    "decision", "decision_input", "signal_version", "signal_transition",
)

revision = '0001_f0'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('allowed_signal_transition',
    sa.Column('from_status', sa.Enum('CANDIDATE', 'REJECTED', 'ACTIVE', 'UPDATED', 'REVOKED', 'EXPIRED', 'NONE', name='from_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('to_status', sa.Enum('CANDIDATE', 'REJECTED', 'ACTIVE', 'UPDATED', 'REVOKED', 'EXPIRED', name='to_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.PrimaryKeyConstraint('from_status', 'to_status', name=op.f('pk_allowed_signal_transition'))
    )
    op.create_table('bookmaker',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=64), nullable=False),
    sa.Column('name', sa.String(length=128), nullable=False),
    sa.Column('kind', sa.Enum('BOOKMAKER', 'EXCHANGE', name='kind', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('stake_step', football_quant.db.types.DecimalType(precision=28, scale=10), nullable=True),
    sa.Column('stake_step_status', sa.Enum('KNOWN', 'UNKNOWN', name='stake_step_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('min_stake', football_quant.db.types.DecimalType(precision=28, scale=10), nullable=True),
    sa.Column('min_stake_status', sa.Enum('KNOWN', 'UNKNOWN', name='min_stake_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bookmaker')),
    sa.UniqueConstraint('code', name=op.f('uq_bookmaker_code'))
    )
    op.create_table('competition',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=32), nullable=False),
    sa.Column('name', sa.String(length=128), nullable=False),
    sa.Column('country', sa.String(length=8), nullable=False),
    sa.Column('kind', sa.Enum('LEAGUE', 'CUP', name='kind', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('aliases', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_competition')),
    sa.UniqueConstraint('code', name=op.f('uq_competition_code'))
    )
    op.create_table('config_version',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('hash', sa.String(length=64), nullable=False),
    sa.Column('content', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_config_version')),
    sa.UniqueConstraint('hash', name=op.f('uq_config_version_hash'))
    )
    op.create_table('cycle',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('lease_name', sa.String(length=64), nullable=False),
    sa.Column('owner_id', sa.String(length=64), nullable=True),
    sa.Column('fencing_token', sa.BigInteger(), nullable=True),
    sa.Column('started_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('finished_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('status', sa.Enum('RUNNING', 'COMPLETED', 'FAILED', 'SKIPPED', 'ABANDONED', name='status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cycle'))
    )
    op.create_table('cycle_lease',
    sa.Column('name', sa.String(length=64), nullable=False),
    sa.Column('owner_id', sa.String(length=64), nullable=True),
    sa.Column('fencing_token', sa.BigInteger(), nullable=False),
    sa.Column('acquired_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('heartbeat_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('lease_until', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('name', name=op.f('pk_cycle_lease'))
    )
    op.create_table('fact_registry',
    sa.Column('fact_uid', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('fact_table', sa.String(length=64), nullable=False),
    sa.Column('available_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('data_nature', sa.Enum('REAL', 'SIMULATED', 'ESTIMATED', name='data_nature', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('fact_uid', name=op.f('pk_fact_registry')),
    sa.UniqueConstraint('fact_uid', 'available_at', name='uq_fact_registry_uid_available'),
    sa.UniqueConstraint('fact_uid', 'fact_table', name='uq_fact_registry_uid_table')
    )
    op.create_table('integrity_audit_run',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('started_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('finished_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('orphans_concrete', sa.Integer(), nullable=False),
    sa.Column('orphans_registry', sa.Integer(), nullable=False),
    sa.Column('hash_mismatches', sa.Integer(), nullable=False),
    sa.Column('future_inputs', sa.Integer(), nullable=False),
    sa.Column('nature_mismatches', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('details', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_integrity_audit_run'))
    )
    op.create_table('signal',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Enum('ARBITRAGE', 'VALUE', name='kind', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('opportunity_id', sa.BigInteger(), nullable=True),
    sa.Column('prediction_id', sa.BigInteger(), nullable=True),
    sa.Column('status', sa.Enum('CANDIDATE', 'REJECTED', 'ACTIVE', 'UPDATED', 'REVOKED', 'EXPIRED', name='status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('closed_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_signal'))
    )
    op.create_table('simulation_run',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('seed', sa.BigInteger(), nullable=False),
    sa.Column('base_time', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('generator_version', sa.String(length=32), nullable=False),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_simulation_run'))
    )
    op.create_table('source',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=64), nullable=False),
    sa.Column('kind', sa.Enum('SIMULATED', 'REAL', name='kind', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('approval_status', sa.Enum('PROPOSED', 'APPROVED', 'REVOKED', name='approval_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('approved_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('approved_by', sa.String(length=128), nullable=True),
    sa.Column('terms_url', sa.String(length=512), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_source')),
    sa.UniqueConstraint('code', name=op.f('uq_source_code'))
    )
    op.create_table('team',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=32), nullable=False),
    sa.Column('canonical_name', sa.String(length=128), nullable=False),
    sa.Column('country', sa.String(length=8), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team')),
    sa.UniqueConstraint('code', name=op.f('uq_team_code'))
    )
    op.create_table('decision',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('cycle_id', sa.Integer(), nullable=True),
    sa.Column('fencing_token', sa.BigInteger(), nullable=True),
    sa.Column('kind', sa.Enum('ARB_EVALUATION', 'SIGNAL_TRANSITION', 'PREDICTION', 'VALUE_EVALUATION', 'ESTIMATE', 'EVALUATION', 'TEST', name='kind', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('decision_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('code_version', sa.String(length=64), nullable=False),
    sa.Column('config_version_id', sa.Integer(), nullable=True),
    sa.Column('env_fingerprint', sa.String(length=64), nullable=False),
    sa.Column('reproducibility', sa.Enum('R1', 'R2', name='reproducibility', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('seed', sa.BigInteger(), nullable=True),
    sa.Column('inputs_hash', sa.String(length=64), nullable=False),
    sa.Column('output_hash', sa.String(length=64), nullable=True),
    sa.Column('output_payload', sa.Text(), nullable=True),
    sa.Column('nature_composition', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['config_version_id'], ['config_version.id'], name=op.f('fk_decision_config_version_id_config_version')),
    sa.ForeignKeyConstraint(['cycle_id'], ['cycle.id'], name=op.f('fk_decision_cycle_id_cycle')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_decision')),
    sa.UniqueConstraint('id', 'decision_at', name='uq_decision_id_decision_at')
    )
    op.create_table('event',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('competition_id', sa.Integer(), nullable=False),
    sa.Column('home_team_id', sa.Integer(), nullable=False),
    sa.Column('away_team_id', sa.Integer(), nullable=False),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('created_by_source_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['away_team_id'], ['team.id'], name=op.f('fk_event_away_team_id_team')),
    sa.ForeignKeyConstraint(['competition_id'], ['competition.id'], name=op.f('fk_event_competition_id_competition')),
    sa.ForeignKeyConstraint(['created_by_source_id'], ['source.id'], name=op.f('fk_event_created_by_source_id_source')),
    sa.ForeignKeyConstraint(['home_team_id'], ['team.id'], name=op.f('fk_event_home_team_id_team')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_event'))
    )
    op.create_table('ingestion_run',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=False),
    sa.Column('cycle_id', sa.Integer(), nullable=True),
    sa.Column('fencing_token', sa.BigInteger(), nullable=True),
    sa.Column('simulation_run_id', sa.Integer(), nullable=True),
    sa.Column('request_fingerprint', sa.String(length=64), nullable=False),
    sa.Column('response_hash', sa.String(length=64), nullable=True),
    sa.Column('started_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('fetched_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('committed_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('provider_status', sa.Enum('OK', 'DEGRADED', 'DOWN', 'RATE_LIMITED', 'ERROR', name='provider_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('outcome', sa.Enum('STORED', 'FAILED', 'PROVIDER_UNAVAILABLE', name='outcome', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('records_in', sa.Integer(), nullable=False),
    sa.Column('records_stored', sa.Integer(), nullable=False),
    sa.Column('records_quarantined', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['cycle_id'], ['cycle.id'], name=op.f('fk_ingestion_run_cycle_id_cycle')),
    sa.ForeignKeyConstraint(['simulation_run_id'], ['simulation_run.id'], name=op.f('fk_ingestion_run_simulation_run_id_simulation_run')),
    sa.ForeignKeyConstraint(['source_id'], ['source.id'], name=op.f('fk_ingestion_run_source_id_source')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ingestion_run'))
    )
    with op.batch_alter_table('ingestion_run', schema=None) as batch_op:
        batch_op.create_index('uq_ingestion_run_stored_response', ['source_id', 'request_fingerprint', 'response_hash'], unique=True, sqlite_where=sa.text("outcome = 'STORED'"), postgresql_where=sa.text("outcome = 'STORED'"))

    op.create_table('team_alias',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('team_id', sa.Integer(), nullable=False),
    sa.Column('alias', sa.String(length=128), nullable=False),
    sa.Column('alias_normalized', sa.String(length=128), nullable=False),
    sa.Column('source_code', sa.String(length=64), nullable=False),
    sa.Column('method', sa.Enum('REFERENCE', 'MANUAL', 'EXACT', 'FUZZY', name='method', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('confidence', football_quant.db.types.DecimalType(precision=28, scale=10), nullable=False),
    sa.Column('valid_from', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('valid_to', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['team_id'], ['team.id'], name=op.f('fk_team_alias_team_id_team')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_team_alias')),
    sa.UniqueConstraint('team_id', 'alias_normalized', 'source_code', name=op.f('uq_team_alias_team_id_alias_normalized_source_code'))
    )
    with op.batch_alter_table('team_alias', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_team_alias_alias_normalized'), ['alias_normalized'], unique=False)

    op.create_table('decision_input',
    sa.Column('decision_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('decision_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('fact_uid', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('available_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('role', sa.String(length=64), nullable=False),
    sa.Column('data_nature', sa.Enum('REAL', 'SIMULATED', 'ESTIMATED', name='data_nature', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.CheckConstraint('available_at <= decision_at', name=op.f('ck_decision_input_no_future_input')),
    sa.ForeignKeyConstraint(['decision_id', 'decision_at'], ['decision.id', 'decision.decision_at'], name='fk_decision_input_decision'),
    sa.ForeignKeyConstraint(['fact_uid', 'available_at'], ['fact_registry.fact_uid', 'fact_registry.available_at'], name='fk_decision_input_fact'),
    sa.PrimaryKeyConstraint('decision_id', 'fact_uid', 'role', name=op.f('pk_decision_input'))
    )
    with op.batch_alter_table('decision_input', schema=None) as batch_op:
        batch_op.create_index('ix_decision_input_fact_uid', ['fact_uid'], unique=False)

    op.create_table('event_external_ref',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=False),
    sa.Column('external_id', sa.String(length=128), nullable=False),
    sa.Column('method', sa.String(length=32), nullable=False),
    sa.Column('confidence', football_quant.db.types.DecimalType(precision=28, scale=10), nullable=False),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['event_id'], ['event.id'], name=op.f('fk_event_external_ref_event_id_event')),
    sa.ForeignKeyConstraint(['source_id'], ['source.id'], name=op.f('fk_event_external_ref_source_id_source')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_event_external_ref')),
    sa.UniqueConstraint('source_id', 'external_id', name=op.f('uq_event_external_ref_source_id_external_id'))
    )
    op.create_table('event_state_fact',
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('kickoff_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('phase', sa.Enum('SCHEDULED', 'LIVE', 'HT', 'FT', 'POSTPONED', 'ABANDONED', 'CANCELLED', name='phase', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('minute', sa.Integer(), nullable=True),
    sa.Column('minute_status', sa.Enum('PRESENT', 'MISSING', 'UNAVAILABLE', 'NOT_APPLICABLE', name='minute_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('score_home', sa.Integer(), nullable=True),
    sa.Column('score_away', sa.Integer(), nullable=True),
    sa.Column('score_status', sa.Enum('PRESENT', 'MISSING', 'UNAVAILABLE', 'NOT_APPLICABLE', name='score_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('fact_uid', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), autoincrement=False, nullable=False),
    sa.Column('fact_table', sa.String(length=64), nullable=False),
    sa.Column('data_nature', sa.Enum('REAL', 'SIMULATED', 'ESTIMATED', name='data_nature', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=True),
    sa.Column('ingestion_run_id', sa.Integer(), nullable=True),
    sa.Column('simulation_run_id', sa.Integer(), nullable=True),
    sa.Column('estimation_decision_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('observed_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('observed_at_status', sa.Enum('PRESENT', 'MISSING', 'UNAVAILABLE', 'NOT_APPLICABLE', name='observed_at_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('time_precision', sa.Enum('EXACT', 'MINUTE', 'HOUR', 'DAY', 'UNKNOWN', name='time_precision', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('fetched_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('available_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('availability_basis', sa.Enum('RECORDED', 'ASSUMED', name='availability_basis', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('quality_flags', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.CheckConstraint("(observed_at IS NULL AND observed_at_status <> 'PRESENT') OR (observed_at IS NOT NULL AND observed_at_status = 'PRESENT')", name=op.f('ck_event_state_fact_observed_at_status_consistent')),
    sa.CheckConstraint("data_nature <> 'ESTIMATED' OR estimation_decision_id IS NOT NULL", name=op.f('ck_event_state_fact_estimated_has_decision')),
    sa.CheckConstraint("data_nature <> 'REAL' OR (source_id IS NOT NULL AND ingestion_run_id IS NOT NULL)", name=op.f('ck_event_state_fact_real_has_source')),
    sa.CheckConstraint("data_nature <> 'SIMULATED' OR (simulation_run_id IS NOT NULL AND ingestion_run_id IS NOT NULL)", name=op.f('ck_event_state_fact_simulated_has_run')),
    sa.CheckConstraint("fact_table = 'event_state_fact'", name=op.f('ck_event_state_fact_fact_table_name')),
    sa.CheckConstraint('available_at >= fetched_at', name=op.f('ck_event_state_fact_available_after_fetched')),
    sa.ForeignKeyConstraint(['estimation_decision_id'], ['decision.id'], name=op.f('fk_event_state_fact_estimation_decision_id_decision')),
    sa.ForeignKeyConstraint(['event_id'], ['event.id'], name=op.f('fk_event_state_fact_event_id_event')),
    sa.ForeignKeyConstraint(['fact_uid', 'available_at'], ['fact_registry.fact_uid', 'fact_registry.available_at'], name='fk_event_state_fact_registry_available'),
    sa.ForeignKeyConstraint(['fact_uid', 'fact_table'], ['fact_registry.fact_uid', 'fact_registry.fact_table'], name='fk_event_state_fact_registry'),
    sa.ForeignKeyConstraint(['ingestion_run_id'], ['ingestion_run.id'], name=op.f('fk_event_state_fact_ingestion_run_id_ingestion_run')),
    sa.ForeignKeyConstraint(['simulation_run_id'], ['simulation_run.id'], name=op.f('fk_event_state_fact_simulation_run_id_simulation_run')),
    sa.ForeignKeyConstraint(['source_id'], ['source.id'], name=op.f('fk_event_state_fact_source_id_source')),
    sa.PrimaryKeyConstraint('fact_uid', name=op.f('pk_event_state_fact'))
    )
    with op.batch_alter_table('event_state_fact', schema=None) as batch_op:
        batch_op.create_index('ix_event_state_fact_pit', ['event_id', 'available_at', 'fact_uid'], unique=False)

    op.create_table('odds_quote_fact',
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('bookmaker_id', sa.Integer(), nullable=False),
    sa.Column('market', sa.Enum('MATCH_1X2', 'OVER_UNDER', 'BTTS', 'ASIAN_HANDICAP', 'DOUBLE_CHANCE', 'DRAW_NO_BET', name='market', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('period', sa.Enum('FT_REGULAR', 'FIRST_HALF', name='period', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('line', football_quant.db.types.DecimalType(precision=28, scale=10), nullable=True),
    sa.Column('line_status', sa.Enum('PRESENT', 'MISSING', 'UNAVAILABLE', 'NOT_APPLICABLE', name='line_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('line_key', sa.String(length=24), nullable=False),
    sa.Column('selection', sa.String(length=32), nullable=False),
    sa.Column('side', sa.Enum('BACK', 'LAY', name='side', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('odds', football_quant.db.types.DecimalType(precision=28, scale=10), nullable=False),
    sa.Column('availability', sa.Enum('OPEN', 'SUSPENDED', 'CLOSED', name='availability', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('max_stake', football_quant.db.types.DecimalType(precision=28, scale=10), nullable=True),
    sa.Column('limit_status', sa.Enum('KNOWN', 'UNKNOWN', name='limit_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('liquidity', football_quant.db.types.DecimalType(precision=28, scale=10), nullable=True),
    sa.Column('liquidity_status', sa.Enum('PRESENT', 'MISSING', 'UNAVAILABLE', 'NOT_APPLICABLE', name='liquidity_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('fact_uid', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), autoincrement=False, nullable=False),
    sa.Column('fact_table', sa.String(length=64), nullable=False),
    sa.Column('data_nature', sa.Enum('REAL', 'SIMULATED', 'ESTIMATED', name='data_nature', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=True),
    sa.Column('ingestion_run_id', sa.Integer(), nullable=True),
    sa.Column('simulation_run_id', sa.Integer(), nullable=True),
    sa.Column('estimation_decision_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('observed_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('observed_at_status', sa.Enum('PRESENT', 'MISSING', 'UNAVAILABLE', 'NOT_APPLICABLE', name='observed_at_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('time_precision', sa.Enum('EXACT', 'MINUTE', 'HOUR', 'DAY', 'UNKNOWN', name='time_precision', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('fetched_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('available_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('availability_basis', sa.Enum('RECORDED', 'ASSUMED', name='availability_basis', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('quality_flags', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.CheckConstraint("(line IS NULL) = (line_status <> 'PRESENT')", name=op.f('ck_odds_quote_fact_line_status_consistent')),
    sa.CheckConstraint("(max_stake IS NULL) = (limit_status = 'UNKNOWN')", name=op.f('ck_odds_quote_fact_limit_status_consistent')),
    sa.CheckConstraint("(observed_at IS NULL AND observed_at_status <> 'PRESENT') OR (observed_at IS NOT NULL AND observed_at_status = 'PRESENT')", name=op.f('ck_odds_quote_fact_observed_at_status_consistent')),
    sa.CheckConstraint("data_nature <> 'ESTIMATED' OR estimation_decision_id IS NOT NULL", name=op.f('ck_odds_quote_fact_estimated_has_decision')),
    sa.CheckConstraint("data_nature <> 'REAL' OR (source_id IS NOT NULL AND ingestion_run_id IS NOT NULL)", name=op.f('ck_odds_quote_fact_real_has_source')),
    sa.CheckConstraint("data_nature <> 'SIMULATED' OR (simulation_run_id IS NOT NULL AND ingestion_run_id IS NOT NULL)", name=op.f('ck_odds_quote_fact_simulated_has_run')),
    sa.CheckConstraint("fact_table = 'odds_quote_fact'", name=op.f('ck_odds_quote_fact_fact_table_name')),
    sa.CheckConstraint('available_at >= fetched_at', name=op.f('ck_odds_quote_fact_available_after_fetched')),
    sa.ForeignKeyConstraint(['bookmaker_id'], ['bookmaker.id'], name=op.f('fk_odds_quote_fact_bookmaker_id_bookmaker')),
    sa.ForeignKeyConstraint(['estimation_decision_id'], ['decision.id'], name=op.f('fk_odds_quote_fact_estimation_decision_id_decision')),
    sa.ForeignKeyConstraint(['event_id'], ['event.id'], name=op.f('fk_odds_quote_fact_event_id_event')),
    sa.ForeignKeyConstraint(['fact_uid', 'available_at'], ['fact_registry.fact_uid', 'fact_registry.available_at'], name='fk_odds_quote_fact_registry_available'),
    sa.ForeignKeyConstraint(['fact_uid', 'fact_table'], ['fact_registry.fact_uid', 'fact_registry.fact_table'], name='fk_odds_quote_fact_registry'),
    sa.ForeignKeyConstraint(['ingestion_run_id'], ['ingestion_run.id'], name=op.f('fk_odds_quote_fact_ingestion_run_id_ingestion_run')),
    sa.ForeignKeyConstraint(['simulation_run_id'], ['simulation_run.id'], name=op.f('fk_odds_quote_fact_simulation_run_id_simulation_run')),
    sa.ForeignKeyConstraint(['source_id'], ['source.id'], name=op.f('fk_odds_quote_fact_source_id_source')),
    sa.PrimaryKeyConstraint('fact_uid', name=op.f('pk_odds_quote_fact'))
    )
    with op.batch_alter_table('odds_quote_fact', schema=None) as batch_op:
        batch_op.create_index('ix_odds_quote_fact_pit', ['event_id', 'bookmaker_id', 'market', 'period', 'line_key', 'selection', 'side', 'available_at', 'fact_uid'], unique=False)

    op.create_table('quarantine_item',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ingestion_run_id', sa.Integer(), nullable=False),
    sa.Column('reason_code', sa.String(length=64), nullable=False),
    sa.Column('detail', sa.Text(), nullable=True),
    sa.Column('raw', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('resolved_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('resolution', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['ingestion_run_id'], ['ingestion_run.id'], name=op.f('fk_quarantine_item_ingestion_run_id_ingestion_run')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_quarantine_item'))
    )
    op.create_table('result_fact',
    sa.Column('event_id', sa.Integer(), nullable=False),
    sa.Column('period', sa.Enum('FT_REGULAR', 'FIRST_HALF', name='period', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('score_home', sa.Integer(), nullable=False),
    sa.Column('score_away', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('OFFICIAL', 'PROVISIONAL', 'CORRECTED', name='status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('fact_uid', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), autoincrement=False, nullable=False),
    sa.Column('fact_table', sa.String(length=64), nullable=False),
    sa.Column('data_nature', sa.Enum('REAL', 'SIMULATED', 'ESTIMATED', name='data_nature', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('source_id', sa.Integer(), nullable=True),
    sa.Column('ingestion_run_id', sa.Integer(), nullable=True),
    sa.Column('simulation_run_id', sa.Integer(), nullable=True),
    sa.Column('estimation_decision_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('observed_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('observed_at_status', sa.Enum('PRESENT', 'MISSING', 'UNAVAILABLE', 'NOT_APPLICABLE', name='observed_at_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('time_precision', sa.Enum('EXACT', 'MINUTE', 'HOUR', 'DAY', 'UNKNOWN', name='time_precision', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('fetched_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('available_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('availability_basis', sa.Enum('RECORDED', 'ASSUMED', name='availability_basis', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('quality_flags', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.CheckConstraint("(observed_at IS NULL AND observed_at_status <> 'PRESENT') OR (observed_at IS NOT NULL AND observed_at_status = 'PRESENT')", name=op.f('ck_result_fact_observed_at_status_consistent')),
    sa.CheckConstraint("data_nature <> 'ESTIMATED' OR estimation_decision_id IS NOT NULL", name=op.f('ck_result_fact_estimated_has_decision')),
    sa.CheckConstraint("data_nature <> 'REAL' OR (source_id IS NOT NULL AND ingestion_run_id IS NOT NULL)", name=op.f('ck_result_fact_real_has_source')),
    sa.CheckConstraint("data_nature <> 'SIMULATED' OR (simulation_run_id IS NOT NULL AND ingestion_run_id IS NOT NULL)", name=op.f('ck_result_fact_simulated_has_run')),
    sa.CheckConstraint("fact_table = 'result_fact'", name=op.f('ck_result_fact_fact_table_name')),
    sa.CheckConstraint('available_at >= fetched_at', name=op.f('ck_result_fact_available_after_fetched')),
    sa.ForeignKeyConstraint(['estimation_decision_id'], ['decision.id'], name=op.f('fk_result_fact_estimation_decision_id_decision')),
    sa.ForeignKeyConstraint(['event_id'], ['event.id'], name=op.f('fk_result_fact_event_id_event')),
    sa.ForeignKeyConstraint(['fact_uid', 'available_at'], ['fact_registry.fact_uid', 'fact_registry.available_at'], name='fk_result_fact_registry_available'),
    sa.ForeignKeyConstraint(['fact_uid', 'fact_table'], ['fact_registry.fact_uid', 'fact_registry.fact_table'], name='fk_result_fact_registry'),
    sa.ForeignKeyConstraint(['ingestion_run_id'], ['ingestion_run.id'], name=op.f('fk_result_fact_ingestion_run_id_ingestion_run')),
    sa.ForeignKeyConstraint(['simulation_run_id'], ['simulation_run.id'], name=op.f('fk_result_fact_simulation_run_id_simulation_run')),
    sa.ForeignKeyConstraint(['source_id'], ['source.id'], name=op.f('fk_result_fact_source_id_source')),
    sa.PrimaryKeyConstraint('fact_uid', name=op.f('pk_result_fact'))
    )
    with op.batch_alter_table('result_fact', schema=None) as batch_op:
        batch_op.create_index('ix_result_fact_pit', ['event_id', 'period', 'available_at', 'fact_uid'], unique=False)

    op.create_table('signal_transition',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('signal_id', sa.Integer(), nullable=False),
    sa.Column('from_status', sa.String(length=32), nullable=False),
    sa.Column('to_status', sa.String(length=32), nullable=False),
    sa.Column('reason_code', sa.String(length=64), nullable=False),
    sa.Column('reason_detail', sa.Text(), nullable=True),
    sa.Column('decision_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['decision_id'], ['decision.id'], name=op.f('fk_signal_transition_decision_id_decision')),
    sa.ForeignKeyConstraint(['from_status', 'to_status'], ['allowed_signal_transition.from_status', 'allowed_signal_transition.to_status'], name='fk_signal_transition_allowed'),
    sa.ForeignKeyConstraint(['signal_id'], ['signal.id'], name=op.f('fk_signal_transition_signal_id_signal')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_signal_transition'))
    )
    op.create_table('signal_version',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('signal_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('CANDIDATE', 'REJECTED', 'ACTIVE', 'UPDATED', 'REVOKED', 'EXPIRED', name='status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('decision_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('payload', sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'), nullable=False),
    sa.Column('valid_until', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['decision_id'], ['decision.id'], name=op.f('fk_signal_version_decision_id_decision')),
    sa.ForeignKeyConstraint(['signal_id'], ['signal.id'], name=op.f('fk_signal_version_signal_id_signal')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_signal_version')),
    sa.UniqueConstraint('signal_id', 'version', name=op.f('uq_signal_version_signal_id_version'))
    )
    op.create_table('outbox_event',
    sa.Column('event_id', sa.String(length=36), nullable=False),
    sa.Column('signal_id', sa.Integer(), nullable=False),
    sa.Column('signal_version_id', sa.Integer(), nullable=False),
    sa.Column('event_type', sa.String(length=64), nullable=False),
    sa.Column('channel', sa.Enum('LIVE', 'DEMO', name='channel', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('payload', sa.Text(), nullable=False),
    sa.Column('decision_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=True),
    sa.Column('created_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['decision_id'], ['decision.id'], name=op.f('fk_outbox_event_decision_id_decision')),
    sa.ForeignKeyConstraint(['signal_id'], ['signal.id'], name=op.f('fk_outbox_event_signal_id_signal')),
    sa.ForeignKeyConstraint(['signal_version_id'], ['signal_version.id'], name=op.f('fk_outbox_event_signal_version_id_signal_version')),
    sa.PrimaryKeyConstraint('event_id', name=op.f('pk_outbox_event')),
    sa.UniqueConstraint('signal_version_id', 'event_type', 'channel', name='uq_outbox_event_version_type_channel')
    )
    op.create_table('delivery',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('event_id', sa.String(length=36), nullable=False),
    sa.Column('target_hash', sa.String(length=64), nullable=False),
    sa.Column('status', sa.Enum('PENDING', 'SENDING', 'SENT', 'RETRY_WAIT', 'FAILED', 'UNCERTAIN', name='status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('lease_owner', sa.String(length=64), nullable=True),
    sa.Column('lease_until', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('next_attempt_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('telegram_message_id', sa.String(length=64), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('retry_after_s', sa.Integer(), nullable=True),
    sa.Column('sent_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('reconciliation_action', sa.Enum('CONFIRMED_DELIVERED', 'RESEND', 'ABANDON', name='reconciliation_action', native_enum=False, create_constraint=True, length=32), nullable=True),
    sa.Column('reconciled_by', sa.String(length=128), nullable=True),
    sa.Column('reconciled_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['event_id'], ['outbox_event.event_id'], name=op.f('fk_delivery_event_id_outbox_event')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_delivery')),
    sa.UniqueConstraint('event_id', 'target_hash', name=op.f('uq_delivery_event_id_target_hash'))
    )
    with op.batch_alter_table('delivery', schema=None) as batch_op:
        batch_op.create_index('ix_delivery_status_next', ['status', 'next_attempt_at'], unique=False)

    op.create_table('delivery_attempt',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('delivery_id', sa.Integer(), nullable=False),
    sa.Column('attempt_no', sa.Integer(), nullable=False),
    sa.Column('started_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=False),
    sa.Column('finished_at', football_quant.db.types.UTCDateTime(timezone=True), nullable=True),
    sa.Column('outcome', sa.Enum('OK', 'HTTP_ERROR', 'TIMEOUT', 'CRASH_RECOVERED', 'LEASE_EXPIRED', name='outcome', native_enum=False, create_constraint=True, length=32), nullable=True),
    sa.Column('http_status', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['delivery_id'], ['delivery.id'], name=op.f('fk_delivery_attempt_delivery_id_delivery')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_delivery_attempt')),
    sa.UniqueConstraint('delivery_id', 'attempt_no', name=op.f('uq_delivery_attempt_delivery_id_attempt_no'))
    )

    allowed = sa.table("allowed_signal_transition", sa.column("from_status", sa.String), sa.column("to_status", sa.String))
    op.bulk_insert(allowed, [{"from_status": str(a), "to_status": str(b)} for a, b in ALLOWED_SIGNAL_TRANSITIONS])

    dialect = op.get_bind().dialect.name
    stmts = ddl.sqlite_create(APPEND_ONLY_TABLES) if dialect == "sqlite" else ddl.postgres_create(APPEND_ONLY_TABLES)
    for stmt in stmts:
        op.execute(stmt)


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    stmts = ddl.sqlite_drop(APPEND_ONLY_TABLES) if dialect == "sqlite" else ddl.postgres_drop(APPEND_ONLY_TABLES)
    for stmt in stmts:
        op.execute(stmt)

    op.drop_table('delivery_attempt')
    with op.batch_alter_table('delivery', schema=None) as batch_op:
        batch_op.drop_index('ix_delivery_status_next')

    op.drop_table('delivery')
    op.drop_table('outbox_event')
    op.drop_table('signal_version')
    op.drop_table('signal_transition')
    with op.batch_alter_table('result_fact', schema=None) as batch_op:
        batch_op.drop_index('ix_result_fact_pit')

    op.drop_table('result_fact')
    op.drop_table('quarantine_item')
    with op.batch_alter_table('odds_quote_fact', schema=None) as batch_op:
        batch_op.drop_index('ix_odds_quote_fact_pit')

    op.drop_table('odds_quote_fact')
    with op.batch_alter_table('event_state_fact', schema=None) as batch_op:
        batch_op.drop_index('ix_event_state_fact_pit')

    op.drop_table('event_state_fact')
    op.drop_table('event_external_ref')
    with op.batch_alter_table('decision_input', schema=None) as batch_op:
        batch_op.drop_index('ix_decision_input_fact_uid')

    op.drop_table('decision_input')
    with op.batch_alter_table('team_alias', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_team_alias_alias_normalized'))

    op.drop_table('team_alias')
    with op.batch_alter_table('ingestion_run', schema=None) as batch_op:
        batch_op.drop_index('uq_ingestion_run_stored_response', sqlite_where=sa.text("outcome = 'STORED'"), postgresql_where=sa.text("outcome = 'STORED'"))

    op.drop_table('ingestion_run')
    op.drop_table('event')
    op.drop_table('decision')
    op.drop_table('team')
    op.drop_table('source')
    op.drop_table('simulation_run')
    op.drop_table('signal')
    op.drop_table('integrity_audit_run')
    op.drop_table('fact_registry')
    op.drop_table('cycle_lease')
    op.drop_table('cycle')
    op.drop_table('config_version')
    op.drop_table('competition')
    op.drop_table('bookmaker')
    op.drop_table('allowed_signal_transition')
