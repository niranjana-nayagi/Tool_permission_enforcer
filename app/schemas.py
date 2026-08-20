from typing import Optional, Any, Dict, List
from pydantic import BaseModel


class AgentCreate(BaseModel):
    name: str
    owning_team: Optional[str] = None


class ManifestCreate(BaseModel):
    agent_id: str
    tool_name: str
    allowed_operations: List[str]  # ["read"], ["read","write"], etc.
    data_scope_rule: str = "session"  # "session" | "*"


class SessionCreate(BaseModel):
    agent_id: str
    customer_id: str


class ToolCallRequest(BaseModel):
    agent_id: str
    session_id: str
    tool_name: str
    operation: str  # read | write | delete
    target_customer_id: str
    payload: Optional[Dict[str, Any]] = None


class ToolCallResponse(BaseModel):
    outcome: str
    reason: Optional[str] = None
    result: Optional[Any] = None
    audit_id: str


class DemoScenarioRequest(BaseModel):
    agent_id: str
    session_id: str
    user_message: str


class CustomerRecordSeed(BaseModel):
    customer_id: str
    name: str = ""
    email: str = ""