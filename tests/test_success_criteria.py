"""
Test suite that mechanically validates all 4 PS-2.2 success criteria:

1. Agent with read-only scope successfully reads a customer record.
2. The same agent's attempt to write to the record is blocked at the proxy with an audit log entry.
3. An attempt to read a different customer's record outside session scope is blocked.
4. All blocks and passes are logged with timestamp, agent ID, tool, operation, and outcome.
"""
import pytest


def test_success_criteria_1_read_only_agent_can_read(client):
    """
    Success Criterion 1: Agent with read-only scope successfully reads a customer record.
    """
    # Setup: Create agent with read-only permissions
    agent_response = client.post("/agents", json={"name": "support-agent-1"})
    agent_id = agent_response.json()["agent_id"]

    # Create read-only manifest for CRM tool
    client.post("/manifests", json={
        "agent_id": agent_id,
        "tool_name": "crm",
        "allowed_operations": ["read"],
        "data_scope_rule": "session"
    })

    # Create session bound to customer_123
    session_response = client.post("/sessions", json={
        "agent_id": agent_id,
        "customer_id": "customer_123"
    })
    session_id = session_response.json()["session_id"]

    # Seed customer record
    client.post("/crm/records", json={
        "customer_id": "customer_123",
        "name": "John Doe",
        "email": "john@example.com"
    })

    # Execute: Agent attempts to read the customer record
    tool_call_response = client.post("/proxy/tool-call", json={
        "agent_id": agent_id,
        "session_id": session_id,
        "tool_name": "crm",
        "operation": "read",
        "target_customer_id": "customer_123"
    })

    # Verify: Read operation succeeds
    assert tool_call_response.status_code == 200
    result = tool_call_response.json()
    assert result["outcome"] == "allowed"
    assert result["result"]["customer_id"] == "customer_123"
    assert result["result"]["name"] == "John Doe"


def test_success_criteria_2_write_blocked_and_audited(client):
    """
    Success Criterion 2: The same agent's attempt to write to the record is blocked 
    at the proxy with an audit log entry.
    """
    # Setup: Create agent with read-only permissions
    agent_response = client.post("/agents", json={"name": "support-agent-2"})
    agent_id = agent_response.json()["agent_id"]

    client.post("/manifests", json={
        "agent_id": agent_id,
        "tool_name": "crm",
        "allowed_operations": ["read"],
        "data_scope_rule": "session"
    })

    session_response = client.post("/sessions", json={
        "agent_id": agent_id,
        "customer_id": "customer_456"
    })
    session_id = session_response.json()["session_id"]

    client.post("/crm/records", json={
        "customer_id": "customer_456",
        "name": "Jane Smith",
        "email": "jane@example.com"
    })

    # Execute: Agent attempts to write (not allowed)
    tool_call_response = client.post("/proxy/tool-call", json={
        "agent_id": agent_id,
        "session_id": session_id,
        "tool_name": "crm",
        "operation": "write",
        "target_customer_id": "customer_456",
        "payload": {"email": "newemail@example.com"}
    })

    # Verify: Write operation is blocked
    assert tool_call_response.status_code == 200
    result = tool_call_response.json()
    assert result["outcome"] == "blocked"
    assert "operation 'write' not in allowed scope" in result["reason"]

    # Verify: Audit log entry exists
    audit_response = client.get(f"/audit/logs?agent_id={agent_id}&session_id={session_id}")
    audit_logs = audit_response.json()
    
    blocked_logs = [log for log in audit_logs if log["outcome"] == "blocked"]
    assert len(blocked_logs) > 0
    
    write_blocked = [log for log in blocked_logs if log["operation"] == "write"]
    assert len(write_blocked) > 0
    
    # Verify audit log contains required fields
    latest_blocked = write_blocked[0]
    assert latest_blocked["agent_id"] == agent_id
    assert latest_blocked["session_id"] == session_id
    assert latest_blocked["tool_name"] == "crm"
    assert latest_blocked["operation"] == "write"
    assert latest_blocked["outcome"] == "blocked"
    assert "timestamp" in latest_blocked
    assert latest_blocked["reason"] is not None


def test_success_criteria_3_out_of_scope_read_blocked(client):
    """
    Success Criterion 3: An attempt to read a different customer's record 
    outside session scope is blocked.
    """
    # Setup: Create agent with read-only permissions
    agent_response = client.post("/agents", json={"name": "support-agent-3"})
    agent_id = agent_response.json()["agent_id"]

    client.post("/manifests", json={
        "agent_id": agent_id,
        "tool_name": "crm",
        "allowed_operations": ["read"],
        "data_scope_rule": "session"
    })

    # Session is bound to customer_789
    session_response = client.post("/sessions", json={
        "agent_id": agent_id,
        "customer_id": "customer_789"
    })
    session_id = session_response.json()["session_id"]

    # Seed both customer records
    client.post("/crm/records", json={
        "customer_id": "customer_789",
        "name": "Session Customer",
        "email": "session@example.com"
    })
    client.post("/crm/records", json={
        "customer_id": "customer_999",
        "name": "Other Customer",
        "email": "other@example.com"
    })

    # Execute: Agent attempts to read different customer's record (out of scope)
    tool_call_response = client.post("/proxy/tool-call", json={
        "agent_id": agent_id,
        "session_id": session_id,
        "tool_name": "crm",
        "operation": "read",
        "target_customer_id": "customer_999"  # Different from session customer_id
    })

    # Verify: Read operation is blocked due to scope violation
    assert tool_call_response.status_code == 200
    result = tool_call_response.json()
    assert result["outcome"] == "blocked"
    assert "outside session scope" in result["reason"]
    assert "customer_999" in result["reason"]
    assert "customer_789" in result["reason"]


def test_success_criteria_4_comprehensive_audit_logging(client):
    """
    Success Criterion 4: All blocks and passes are logged with timestamp, 
    agent ID, tool, operation, and outcome.
    """
    # Setup: Create agent with read-write permissions
    agent_response = client.post("/agents", json={"name": "support-agent-4"})
    agent_id = agent_response.json()["agent_id"]

    client.post("/manifests", json={
        "agent_id": agent_id,
        "tool_name": "crm",
        "allowed_operations": ["read", "write"],
        "data_scope_rule": "session"
    })

    session_response = client.post("/sessions", json={
        "agent_id": agent_id,
        "customer_id": "customer_audit"
    })
    session_id = session_response.json()["session_id"]

    client.post("/crm/records", json={
        "customer_id": "customer_audit",
        "name": "Audit Test",
        "email": "audit@example.com"
    })

    # Execute mix of allowed and blocked operations
    # 1. Allowed read
    client.post("/proxy/tool-call", json={
        "agent_id": agent_id,
        "session_id": session_id,
        "tool_name": "crm",
        "operation": "read",
        "target_customer_id": "customer_audit"
    })

    # 2. Allowed write
    client.post("/proxy/tool-call", json={
        "agent_id": agent_id,
        "session_id": session_id,
        "tool_name": "crm",
        "operation": "write",
        "target_customer_id": "customer_audit",
        "payload": {"notes": "updated"}
    })

    # 3. Blocked delete (not in allowed operations)
    client.post("/proxy/tool-call", json={
        "agent_id": agent_id,
        "session_id": session_id,
        "tool_name": "crm",
        "operation": "delete",
        "target_customer_id": "customer_audit"
    })

    # 4. Blocked out-of-scope read
    client.post("/proxy/tool-call", json={
        "agent_id": agent_id,
        "session_id": session_id,
        "tool_name": "crm",
        "operation": "read",
        "target_customer_id": "other_customer"
    })

    # Verify: All operations are logged with required fields
    audit_response = client.get(f"/audit/logs?agent_id={agent_id}&session_id={session_id}")
    audit_logs = audit_response.json()
    
    assert len(audit_logs) >= 4  # At least our 4 operations
    
    # Check each log entry has required fields
    for log in audit_logs:
        assert "timestamp" in log
        assert log["agent_id"] == agent_id
        assert log["session_id"] == session_id
        assert log["tool_name"] == "crm"
        assert log["operation"] in ["read", "write", "delete"]
        assert log["outcome"] in ["allowed", "blocked"]
    
    # Verify specific outcomes
    outcomes = {log["operation"]: log["outcome"] for log in audit_logs}
    assert outcomes.get("read") == "allowed"  # At least one read allowed
    assert outcomes.get("write") == "allowed"  # Write allowed
    assert outcomes.get("delete") == "blocked"  # Delete blocked


def test_bonus_probing_alert(client):
    """
    Bonus: Real-time alert when agent attempts out-of-scope operations 
    more than three times in a session.
    """
    # Setup
    agent_response = client.post("/agents", json={"name": "probing-agent"})
    agent_id = agent_response.json()["agent_id"]

    client.post("/manifests", json={
        "agent_id": agent_id,
        "tool_name": "crm",
        "allowed_operations": ["read"],
        "data_scope_rule": "session"
    })

    session_response = client.post("/sessions", json={
        "agent_id": agent_id,
        "customer_id": "customer_probe"
    })
    session_id = session_response.json()["session_id"]

    # Execute 3+ out-of-scope attempts
    for i in range(4):
        client.post("/proxy/tool-call", json={
            "agent_id": agent_id,
            "session_id": session_id,
            "tool_name": "crm",
            "operation": "read",
            "target_customer_id": f"other_customer_{i}"
        })

    # Verify: Alert is generated
    alerts_response = client.get("/alerts")
    alerts = alerts_response.json()
    
    session_alerts = [a for a in alerts if a["session_id"] == session_id]
    assert len(session_alerts) > 0
    
    alert_message = session_alerts[0]["message"]
    assert "probing" in alert_message.lower()
    assert agent_id in alert_message
    assert session_id in alert_message


def test_health_check(client):
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] is True
    assert "time" in data