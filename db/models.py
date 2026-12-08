from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    Text,
    JSON,
)
from sqlalchemy.orm import relationship
from .database import Base


def utc_now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    hashed_password = Column(String(256), nullable=False)
    role = Column(String(32), nullable=False, default="inspector")  # inspector, approver, admin
    created_at = Column(DateTime, default=utc_now)


class Instrument(Base):
    __tablename__ = "instruments"

    id = Column(Integer, primary_key=True, index=True)
    serial_number = Column(String(128), unique=True, index=True, nullable=False)
    make = Column(String(128), nullable=False)
    model = Column(String(128), nullable=False)
    accuracy_class = Column(String(16), nullable=False)  # I, II, III, IIII
    max_capacity_kg = Column(Float, nullable=False)
    scale_interval_e_g = Column(Float, nullable=False)
    created_at = Column(DateTime, default=utc_now)

    sessions = relationship("VerificationSession", back_populates="instrument")


class VerificationSession(Base):
    __tablename__ = "verification_sessions"

    id = Column(Integer, primary_key=True, index=True)
    instrument_id = Column(Integer, ForeignKey("instruments.id"), nullable=False)
    status = Column(String(32), default="intake", nullable=False)
    # intake -> evaluating -> awaiting_approval -> approved / rejected
    created_by = Column(String(64), nullable=False)
    approved_by = Column(String(64), nullable=True)
    approval_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    instrument = relationship("Instrument", back_populates="sessions")
    memories = relationship("AgentMemory", back_populates="session", cascade="all, delete-orphan")
    results = relationship("VerificationResult", back_populates="session", cascade="all, delete-orphan")
    certificate = relationship("Certificate", back_populates="session", uselist=False)


class AgentMemory(Base):
    """Persistent SQL memory for agent reasoning, tool calls, and state checkpoints."""
    __tablename__ = "agent_memory"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("verification_sessions.id"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False)
    step_index = Column(Integer, nullable=False, default=0)
    state_json = Column(JSON, nullable=False)
    reasoning = Column(Text, nullable=True)
    tool_calls = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=utc_now)

    session = relationship("VerificationSession", back_populates="memories")


class VerificationResult(Base):
    __tablename__ = "verification_results"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("verification_sessions.id"), nullable=False, index=True)
    test_load_kg = Column(Float, nullable=False)
    observed_reading_kg = Column(Float, nullable=False)
    error_g = Column(Float, nullable=False)
    mpe_limit_g = Column(Float, nullable=False)
    passed = Column(Boolean, nullable=False)
    cited_standard = Column(Text, nullable=True)

    session = relationship("VerificationSession", back_populates="results")


class Certificate(Base):
    __tablename__ = "certificates"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("verification_sessions.id"), unique=True, nullable=False)
    certificate_number = Column(String(64), unique=True, index=True, nullable=False)
    issued_at = Column(DateTime, default=utc_now)
    evidence_hash = Column(String(128), nullable=False)
    certificate_json = Column(JSON, nullable=False)

    session = relationship("VerificationSession", back_populates="certificate")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)
    resource = Column(String(128), nullable=False)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=utc_now)
