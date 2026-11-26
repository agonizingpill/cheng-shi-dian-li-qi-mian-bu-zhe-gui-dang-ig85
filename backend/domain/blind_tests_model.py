from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Table,
    UniqueConstraint,
)

from core.db import metadata


blind_tests = Table(
    'blind_tests',
    metadata,
    Column('code', String(64), primary_key=True),
    Column('flag', String(160), ForeignKey('flag_archive.code'), nullable=False),
    Column('status', String(32), nullable=False, default='open'),
    Column('state', String(32), nullable=True),
    Column('slot_counter', Integer, nullable=False, default=0),
    Column('token', String(80), nullable=True, unique=True),
    Column('cluster_token', String(80), nullable=True, unique=True),
    Column('cluster_plan', JSON, nullable=True),
    Column('cluster_count', Integer, nullable=True),
    Column('reference_count', Integer, nullable=True),
    Column('eligible_sample', String(64), nullable=True),
    Column('selected_sample', String(64), ForeignKey('crease_samples.code'), nullable=True),
    Column('first_sample', String(64), nullable=True),
    Column('second_sample', String(64), nullable=True),
    Column('third_sample', String(64), nullable=True),
    Column('decision', String(32), nullable=True),
    Column('decision_note', String(255), nullable=True),
    Column('created_at', DateTime(timezone=True), nullable=True),
    Column('updated_at', DateTime(timezone=True), nullable=True),
)


blind_readings = Table(
    'blind_readings',
    metadata,
    Column('code', String(64), ForeignKey('crease_samples.code'), primary_key=True),
    Column('sheet', String(64), ForeignKey('blind_tests.code'), nullable=False),
    Column('slot', Integer, nullable=False),
    Column('principal', String(160), nullable=True),
    Column('measurer', String(160), nullable=True),
    Column('idempotency_key', String(160), nullable=True, unique=True),
    Column('cluster_id', Integer, nullable=True),
    Column('created_at', DateTime(timezone=True), nullable=True),
    UniqueConstraint('sheet', 'slot', name='uq_blind_readings_sheet_slot'),
    UniqueConstraint('sheet', 'measurer', name='uq_blind_readings_sheet_measurer'),
)
