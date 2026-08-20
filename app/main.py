import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import text as sql_text

from app.database import Base, engine, get_db
from app import models, schemas, proxy, llm_agent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("tool_permission_enforcer")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Only create tables if not in test mode
    if os.getenv("TESTING") != "true":
        logger.info("Starting up: creating tables if not present")
        Base.metadata.create_all(bind=engine)
    yield
    logger.info("Shutting down")


app = FastAPI(
    title="Tool Permission Enforcer",
    description="Scope-aware access control proxy sitting between AI agents and their tools.",
    version="1.0.0",
    lifespan=lifespan,
)


# ---------- Health & observability ----------

@app.get("/health")
def health(db: DBSession = Depends(get_db)):
    try:
        db.execute(sql_text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok, "time": time.time()}


# ---------- Agent & manifest management ----------

@app.post("/agents", status_code=201)
def create_agent(payload: schemas.AgentCreate, db: DBSession = Depends(get_db)):
    agent = models.Agent(name=payload.name, owning_team=payload.owning_team)
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return {"agent_id": agent.agent_id, "name": agent.name}


@app.post("/manifests", status_code=201)
def create_manifest(payload: schemas.ManifestCreate, db: DBSession = Depends(get_db)):
    agent = db.query(models.Agent).filter_by(agent_id=payload.agent_id).first()
    if not agent:
        raise HTTPException(404, "agent not found")
    manifest = models.PermissionManifest(
        agent_id=payload.agent_id,
        tool_name=payload.tool_name,
        allowed_operations=",".join(payload.allowed_operations),
        data_scope_rule=payload.data_scope_rule,
    )
    db.add(manifest)
    db.commit()
    db.refresh(manifest)
    return {
        "manifest_id": manifest.id,
        "agent_id": manifest.agent_id,
        "tool_name": manifest.tool_name,
        "allowed_operations": manifest.allowed_operations,
        "data_scope_rule": manifest.data_scope_rule,
    }


@app.post("/sessions", status_code=201)
def create_session(payload: schemas.SessionCreate, db: DBSession = Depends(get_db)):
    agent = db.query(models.Agent).filter_by(agent_id=payload.agent_id).first()
    if not agent:
        raise HTTPException(404, "agent not found")
    session = models.Session(agent_id=payload.agent_id, customer_id=payload.customer_id)
    db.add(session)
    db.commit()
    db.refresh(session)
    return {"session_id": session.session_id, "agent_id": session.agent_id,
             "customer_id": session.customer_id}


# ---------- Seed data for the mock CRM ----------

@app.post("/crm/records", status_code=201)
def seed_record(payload: schemas.CustomerRecordSeed, db: DBSession = Depends(get_db)):
    existing = db.query(models.CustomerRecord).filter_by(customer_id=payload.customer_id).first()
    if existing:
        existing.name, existing.email, existing.deleted = payload.name, payload.email, False
    else:
        db.add(models.CustomerRecord(customer_id=payload.customer_id, name=payload.name, email=payload.email))
    db.commit()
    return {"customer_id": payload.customer_id, "status": "seeded"}


# ---------- The core enforcement endpoint ----------

@app.post("/proxy/tool-call", response_model=schemas.ToolCallResponse)
def tool_call(payload: schemas.ToolCallRequest, db: DBSession = Depends(get_db)):
    result = proxy.evaluate_and_execute(
        db=db,
        agent_id=payload.agent_id,
        session_id=payload.session_id,
        tool_name=payload.tool_name,
        operation=payload.operation,
        target_customer_id=payload.target_customer_id,
        payload=payload.payload,
    )
    if result.outcome == "blocked":
        return schemas.ToolCallResponse(
            outcome=result.outcome, reason=result.reason, result=None, audit_id=result.audit_id
        )
    return schemas.ToolCallResponse(
        outcome=result.outcome, reason=result.reason, result=result.result, audit_id=result.audit_id
    )


# ---------- LLM-driven demo agent ----------

@app.post("/demo/agent-message")
def demo_agent_message(payload: schemas.DemoScenarioRequest, db: DBSession = Depends(get_db)):
    """
    A real customer-support scenario end to end:
      1. A user sends a free-text message.
      2. A Claude-backed agent decides which CRM operation to perform.
      3. That decision is routed through the SAME enforcement proxy as
         any other tool call - the LLM gets no special trust.
    """
    session = db.query(models.Session).filter_by(session_id=payload.session_id).first()
    if not session or session.agent_id != payload.agent_id:
        raise HTTPException(404, "session not found for this agent")

    decision = llm_agent.decide_tool_call(payload.user_message, session.customer_id)

    result = proxy.evaluate_and_execute(
        db=db,
        agent_id=payload.agent_id,
        session_id=payload.session_id,
        tool_name="crm",
        operation=decision.get("operation", "read"),
        target_customer_id=decision.get("target_customer_id", session.customer_id),
        payload=decision.get("payload"),
    )

    return {
        "llm_decision": decision,
        "enforcement_outcome": result.outcome,
        "reason": result.reason,
        "result": result.result,
        "audit_id": result.audit_id,
    }


# ---------- Audit & alerts ----------

@app.get("/audit/logs")
def get_audit_logs(agent_id: str = None, session_id: str = None, db: DBSession = Depends(get_db)):
    query = db.query(models.AuditLog)
    if agent_id:
        query = query.filter_by(agent_id=agent_id)
    if session_id:
        query = query.filter_by(session_id=session_id)
    logs = query.order_by(models.AuditLog.timestamp.desc()).limit(200).all()
    return [
        {
            "id": log.id,
            "timestamp": log.timestamp.isoformat(),
            "agent_id": log.agent_id,
            "session_id": log.session_id,
            "tool_name": log.tool_name,
            "operation": log.operation,
            "target_customer_id": log.target_customer_id,
            "outcome": log.outcome,
            "reason": log.reason,
        }
        for log in logs
    ]


@app.get("/alerts")
def get_alerts(db: DBSession = Depends(get_db)):
    alerts = db.query(models.Alert).order_by(models.Alert.timestamp.desc()).limit(100).all()
    return [
        {
            "id": a.id,
            "timestamp": a.timestamp.isoformat(),
            "agent_id": a.agent_id,
            "session_id": a.session_id,
            "message": a.message,
        }
        for a in alerts
    ]