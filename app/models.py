import datetime
import uuid

from sqlalchemy import (
    Column, String, Boolean, DateTime, ForeignKey, Text, Integer, JSON
)
from sqlalchemy.orm import relationship

from app.database import Base


def gen_id() -> str:
    return str(uuid.uuid4())


class Agent(Base):
    __tablename__ = "agents"

    agent_id = Column(String, primary_key=True, default=gen_id)
    name = Column(String, nullable=False)
    owning_team = Column(String, nullable=True)
    status = Column(String, default="active")  # active / suspended
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    manifests = relationship("PermissionManifest", back_populates="agent")


class PermissionManifest(Base):
    """
    One row = one permission grant for an agent on a specific tool.

    allowed_operations: comma-separated subset of {read, write, delete}
    data_scope_rule: a small declarative rule describing what data the
        agent may touch. Supported today:
          - "session"  -> record's customer_id must equal the session's
                          customer_id (dynamic, evaluated at call time)
          - "*"        -> no scope restriction (full tool access)
    """
    __tablename__ = "permission_manifests"

    id = Column(String, primary_key=True, default=gen_id)
    agent_id = Column(String, ForeignKey("agents.agent_id"), nullable=False)
    tool_name = Column(String, nullable=False)
    allowed_operations = Column(String, nullable=False)  # "read,write"
    data_scope_rule = Column(String, default="session")

    agent = relationship("Agent", back_populates="manifests")


class Session(Base):
    """
    Session context the proxy injects into scope evaluation.
    e.g. a customer-support session is bound to one customer_id;
    the agent may only touch that customer's records for this session.
    """
    __tablename__ = "sessions"

    session_id = Column(String, primary_key=True, default=gen_id)
    agent_id = Column(String, ForeignKey("agents.agent_id"), nullable=False)
    customer_id = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    out_of_scope_attempts = Column(Integer, default=0)


class CustomerRecord(Base):
    """The protected resource the mock CRM tool operates on."""
    __tablename__ = "customer_records"

    customer_id = Column(String, primary_key=True)
    name = Column(String)
    email = Column(String)
    notes = Column(Text, default="")
    deleted = Column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String, primary_key=True, default=gen_id)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    agent_id = Column(String, nullable=False)
    session_id = Column(String, nullable=True)
    tool_name = Column(String, nullable=False)
    operation = Column(String, nullable=False)
    target_customer_id = Column(String, nullable=True)
    outcome = Column(String, nullable=False)  # allowed / blocked
    reason = Column(String, nullable=True)
    request_payload = Column(JSON, nullable=True)


class Alert(Base):
    """Real-time probing alert (bonus feature)."""
    __tablename__ = "alerts"

    id = Column(String, primary_key=True, default=gen_id)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    agent_id = Column(String, nullable=False)
    session_id = Column(String, nullable=False)
    message = Column(String, nullable=False)