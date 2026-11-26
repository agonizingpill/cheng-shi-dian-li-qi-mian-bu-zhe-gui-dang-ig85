from sqlalchemy import Boolean, CheckConstraint, Column, Float, ForeignKey, Integer, JSON, String, Table

from core.db import metadata


crease_samples = Table('crease_samples', metadata,
    Column('code', String(64), primary_key=True),
    Column('flag', String(160), ForeignKey('flag_archive.code'), nullable=False),
    Column('depth', Float, nullable=False),
    Column('width', Float, nullable=False),
    Column('lines', Integer, nullable=False),
    Column('signed', Boolean, nullable=False),
    # Optional denormalized blind-workflow fields.  The authoritative workflow
    # rows live in blind_tests/blind_readings; these help callers that expect
    # the crease record itself to carry its ticket and cluster assignment.
    Column('blind_sheet', String(64), nullable=True),
    Column('blind_round', Integer, nullable=True),
    Column('measurer', String(160), nullable=True),
    Column('idempotency_key', String(160), nullable=True),
    Column('cluster_id', Integer, nullable=True),
    CheckConstraint('depth > 0'),
    CheckConstraint('width > 0'),
    CheckConstraint('lines > 0'),
)
