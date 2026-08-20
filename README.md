# Tool Permission Enforcer

A production-ready scope-aware access control proxy that sits between AI agents and their tools, enforcing fine-grained permissions at the infrastructure level.

## Problem Statement (PS-2.2)

An agent has access to a CRM tool with full infrastructure permissions (read, write, delete). The agent's policy specifies it should only read records for the customer currently in the session, but nothing enforces this narrower scope at the infrastructure level.

This solution implements a proxy layer that enforces fine-grained, scope-aware access control on every tool call an agent makes.

## Features

- **Permission Manifests**: Define agent-specific permissions per tool (operations + data scope rules)
- **Session-Scoped Rules**: Dynamic context injection allows rules like "customer_id must equal session customer_id"
- **Enforcement Proxy**: All tool calls are evaluated against manifests before reaching actual tools
- **Comprehensive Audit Logging**: Every call logged with timestamp, agent ID, tool, operation, outcome, and reason
- **Real LLM Integration**: Claude-powered demo agent demonstrating genuine AI tool use governance
- **Probing Detection**: Automatic alerts when agents attempt 3+ out-of-scope operations in a session
- **Health Checks**: Built-in health endpoint with database connectivity monitoring
- **Production-Ready**: Docker containerization, PaaS deployment configs, structured logging

## Architecture

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────┐
│   LLM Agent │────▶│ Enforcement Proxy │────▶│ Mock CRM    │
│ (Claude)    │     │  - Manifest Check│     │  - Read     │
└─────────────┘     │  - Scope Eval    │     │  - Write    │
                    │  - Audit Log     │     │  - Delete   │
                    └──────────────────┘     └─────────────┘
                            │
                            ▼
                    ┌──────────────┐
                    │   Database   │
                    │ - Agents     │
                    │ - Manifests  │
                    │ - Sessions   │
                    │ - Audit Logs │
                    │ - Alerts     │
                    └──────────────┘
```

## Quick Start

### Local Development

1. **Clone and install dependencies:**
```bash
cd tool-permission-enforcer
pip install -r requirements.txt
```

2. **Set environment variables (optional for local testing):**
```bash
export ANTHROPIC_API_KEY="your-api-key"  # Optional, for real LLM integration
export DATABASE_URL="sqlite:///./tool_enforcer.db"  # Default, can use Postgres
```

3. **Run the server:**
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

4. **Access the API:**
- API: http://localhost:8000
- Interactive docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

### Running Tests

The test suite mechanically validates all 4 PS-2.2 success criteria:

```bash
pytest tests/test_success_criteria.py -v
```

Test coverage:
- ✅ Agent with read-only scope successfully reads a customer record
- ✅ Write attempt blocked with audit log entry
- ✅ Out-of-scope read attempt blocked
- ✅ All operations logged with required fields
- ✅ Probing alert after 3+ violations
- ✅ Health check functionality

## Deployment

### Render (Recommended)

1. **Create a Render account** at [render.com](https://render.com)

2. **Deploy via GitHub:**
   - Push this repository to GitHub
   - In Render dashboard, click "New +"
   - Select "Web Service"
   - Connect your GitHub repository
   - Render will automatically detect the `render.yaml` configuration

3. **Set environment variables in Render dashboard:**
   - `ANTHROPIC_API_KEY`: Your Anthropic API key (for real LLM integration)
   - `DATABASE_URL`: Auto-configured by Render from render.yaml

4. **Deploy:**
   - Click "Create Web Service"
   - Render will build and deploy with free Postgres database

### Fly.io

1. **Install Fly CLI:**
```bash
curl -L https://fly.io/install.sh | sh
```

2. **Login and deploy:**
```bash
fly auth login
fly launch
fly postgres create --name tool-enforcer-db
fly secrets set DATABASE_URL="postgresql://..."
fly secrets set ANTHROPIC_API_KEY="your-key"
fly deploy
```

### Railway

1. **Install Railway CLI:**
```bash
npm install -g @railway/cli
railway login
```

2. **Deploy:**
```bash
railway init
railway add postgresql
railway variables set DATABASE_URL=$DATABASE_URL
railway variables set ANTHROPIC_API_KEY="your-key"
railway up
```

## API Usage

### 1. Create an Agent
```bash
curl -X POST http://localhost:8000/agents \
  -H "Content-Type: application/json" \
  -d '{"name": "support-agent", "owning_team": "customer-success"}'
```

### 2. Create Permission Manifest
```bash
curl -X POST http://localhost:8000/manifests \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "agent-id-from-step-1",
    "tool_name": "crm",
    "allowed_operations": ["read"],
    "data_scope_rule": "session"
  }'
```

### 3. Create Session
```bash
curl -X POST http://localhost:8000/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "agent-id-from-step-1",
    "customer_id": "customer_123"
  }'
```

### 4. Seed Customer Data
```bash
curl -X POST http://localhost:8000/crm/records \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "customer_123",
    "name": "John Doe",
    "email": "john@example.com"
  }'
```

### 5. Execute Tool Call (Through Proxy)
```bash
curl -X POST http://localhost:8000/proxy/tool-call \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "agent-id",
    "session_id": "session-id",
    "tool_name": "crm",
    "operation": "read",
    "target_customer_id": "customer_123"
  }'
```

### 6. LLM-Powered Demo Agent
```bash
curl -X POST http://localhost:8000/demo/agent-message \
  -H "Content-Type: application/json" \
  -d '{
    "agent_id": "agent-id",
    "session_id": "session-id",
    "user_message": "Can you tell me my account details?"
  }'
```

### 7. View Audit Logs
```bash
curl http://localhost:8000/audit/logs?agent_id=agent-id&session_id=session-id
```

### 8. View Alerts
```bash
curl http://localhost:8000/alerts
```

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DATABASE_URL` | No | `sqlite:///./tool_enforcer.db` | Database connection string |
| `ANTHROPIC_API_KEY` | No | `None` | Anthropic API key for LLM integration |
| `ANTHROPIC_MODEL` | No | `claude-sonnet-4-5` | Claude model to use |

## Success Criteria Validation

The system mechanically validates all PS-2.2 success criteria:

### ✅ Criterion 1: Read-Only Agent Can Read
An agent with read-only scope successfully reads a customer record within session scope.

### ✅ Criterion 2: Write Blocked and Audited
The same agent's attempt to write is blocked at the proxy with a complete audit log entry.

### ✅ Criterion 3: Out-of-Scope Read Blocked
An attempt to read a different customer's record outside session scope is blocked.

### ✅ Criterion 4: Comprehensive Audit Logging
All blocks and passes are logged with timestamp, agent ID, tool, operation, and outcome.

### 🎁 Bonus: Probing Alert
Real-time alert when an agent attempts 3+ out-of-scope operations in a session.

## Docker Usage

### Build Image
```bash
docker build -t tool-permission-enforcer .
```

### Run Container
```bash
docker run -p 8000:8000 \
  -e DATABASE_URL="postgresql://user:pass@host:5432/db" \
  -e ANTHROPIC_API_KEY="your-key" \
  tool-permission-enforcer
```

### Docker Compose (with Postgres)
```yaml
version: '3.8'
services:
  app:
    build: .
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=postgresql://postgres:password@db:5432/tool_enforcer
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
    depends_on:
      - db
  
  db:
    image: postgres:15
    environment:
      - POSTGRES_DB=tool_enforcer
      - POSTGRES_PASSWORD=password
    volumes:
      - postgres_data:/var/lib/postgresql/data

volumes:
  postgres_data:
```

## Project Structure

```
tool-permission-enforcer/
├── app/
│   ├── __init__.py
│   ├── database.py          # Database configuration
│   ├── models.py            # SQLAlchemy models
│   ├── schemas.py           # Pydantic schemas
│   ├── mock_crm.py          # Mock CRM tool
│   ├── proxy.py             # Enforcement proxy logic
│   ├── llm_agent.py         # Claude-powered agent
│   └── main.py              # FastAPI application
├── tests/
│   ├── __init__.py
│   └── test_success_criteria.py  # Validation tests
├── requirements.txt
├── Dockerfile
├── render.yaml
└── README.md
```

## License

MIT License - feel free to use this as a template for your own AI governance infrastructure.