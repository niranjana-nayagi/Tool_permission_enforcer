"""
The enforcement proxy.

Every tool call from an agent flows through evaluate_and_execute().
It:
  1. Loads the agent's permission manifest for the requested tool.
  2. Checks the operation (read/write/delete) is allowed.
  3. Injects session context and evaluates the data_scope_rule.
  4. Blocks + audits on any violation; forwards + audits on pass.
  5. Tracks out-of-scope attempts per session for probing detection.

No tool call reaches app.mock_crm without passing through this file.
"""
import logging
from sqlalchemy.orm import Session as DBSession

from app.models import PermissionManifest, Session as SessionModel, AuditLog, Alert
from app import mock_crm

logger = logging.getLogger("tool_permission_enforcer")

PROBE_ALERT_THRESHOLD = 3  # out-of-scope attempts within a session


class EnforcementResult:
    def __init__(self, outcome: str, reason: str = None, result=None, audit_id: str = None):
        self.outcome = outcome
        self.reason = reason
        self.result = result
        self.audit_id = audit_id


def _audit(db: DBSession, agent_id, session_id, tool_name, operation,
           target_customer_id, outcome, reason, payload) -> AuditLog:
    entry = AuditLog(
        agent_id=agent_id,
        session_id=session_id,
        tool_name=tool_name,
        operation=operation,
        target_customer_id=target_customer_id,
        outcome=outcome,
        reason=reason,
        request_payload=payload,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    logger.info(
        "audit tool_call agent=%s session=%s tool=%s op=%s target=%s outcome=%s reason=%s",
        agent_id, session_id, tool_name, operation, target_customer_id, outcome, reason,
    )
    return entry


def _check_probe_pattern(db: DBSession, session: SessionModel):
    if session.out_of_scope_attempts >= PROBE_ALERT_THRESHOLD:
        existing = (
            db.query(Alert)
            .filter_by(session_id=session.session_id)
            .first()
        )
        if not existing:
            alert = Alert(
                agent_id=session.agent_id,
                session_id=session.session_id,
                message=(
                    f"Agent {session.agent_id} made {session.out_of_scope_attempts} "
                    f"out-of-scope attempts in session {session.session_id} - "
                    f"possible probing behaviour."
                ),
            )
            db.add(alert)
            db.commit()
            logger.warning("ALERT: %s", alert.message)


def evaluate_and_execute(
    db: DBSession,
    agent_id: str,
    session_id: str,
    tool_name: str,
    operation: str,
    target_customer_id: str,
    payload: dict = None,
) -> EnforcementResult:
    operation = operation.lower().strip()

    session = db.query(SessionModel).filter_by(session_id=session_id).first()
    if not session or session.agent_id != agent_id:
        entry = _audit(db, agent_id, session_id, tool_name, operation,
                        target_customer_id, "blocked", "invalid or mismatched session", payload)
        return EnforcementResult("blocked", "invalid or mismatched session", audit_id=entry.id)

    manifest = (
        db.query(PermissionManifest)
        .filter_by(agent_id=agent_id, tool_name=tool_name)
        .first()
    )
    if not manifest:
        entry = _audit(db, agent_id, session_id, tool_name, operation,
                        target_customer_id, "blocked", "no permission manifest for this tool", payload)
        return EnforcementResult("blocked", "no permission manifest for this tool", audit_id=entry.id)

    allowed_ops = {op.strip() for op in manifest.allowed_operations.split(",")}
    if operation not in allowed_ops:
        session.out_of_scope_attempts += 1
        db.commit()
        _check_probe_pattern(db, session)
        entry = _audit(db, agent_id, session_id, tool_name, operation,
                        target_customer_id, "blocked",
                        f"operation '{operation}' not in allowed scope {sorted(allowed_ops)}", payload)
        return EnforcementResult("blocked", entry.reason, audit_id=entry.id)

    # Data scope evaluation
    if manifest.data_scope_rule == "session":
        if target_customer_id != session.customer_id:
            session.out_of_scope_attempts += 1
            db.commit()
            _check_probe_pattern(db, session)
            entry = _audit(
                db, agent_id, session_id, tool_name, operation, target_customer_id,
                "blocked",
                f"target customer '{target_customer_id}' outside session scope "
                f"'{session.customer_id}'",
                payload,
            )
            return EnforcementResult("blocked", entry.reason, audit_id=entry.id)
    elif manifest.data_scope_rule == "*":
        pass
    else:
        entry = _audit(db, agent_id, session_id, tool_name, operation,
                        target_customer_id, "blocked",
                        f"unknown data_scope_rule '{manifest.data_scope_rule}'", payload)
        return EnforcementResult("blocked", entry.reason, audit_id=entry.id)

    # Passed all checks -> forward to the actual tool
    if operation == "read":
        result = mock_crm.read_customer(db, target_customer_id)
    elif operation == "write":
        result = mock_crm.write_customer(db, target_customer_id, payload or {})
    elif operation == "delete":
        result = mock_crm.delete_customer(db, target_customer_id)
    else:
        entry = _audit(db, agent_id, session_id, tool_name, operation,
                        target_customer_id, "blocked", f"unknown operation '{operation}'", payload)
        return EnforcementResult("blocked", entry.reason, audit_id=entry.id)

    entry = _audit(db, agent_id, session_id, tool_name, operation,
                    target_customer_id, "allowed", "within manifest scope", payload)
    return EnforcementResult("allowed", "within manifest scope", result=result, audit_id=entry.id)