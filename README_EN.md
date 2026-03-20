# **SpaceMV-ScAI Agent: Agent Module for the Intelligent Constellation Management Platform**
<div align="center">

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Backend](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Workflow](https://img.shields.io/badge/Workflow-LangGraph-121212)](https://www.langchain.com/langgraph)
[![Protocol](https://img.shields.io/badge/Tools-MCP-5B5BD6)](https://modelcontextprotocol.io/)
[![Database](https://img.shields.io/badge/Database-ClickHouse-FFCC00?logo=clickhouse&logoColor=black)](https://clickhouse.com/)
[![Frontend](https://img.shields.io/badge/Frontend-React%20%2B%20Vite-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Deploy](https://img.shields.io/badge/Deploy-Docker-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)

[**简体中文**](./README.md) | [**English**](./README_EN.md)

</div>

<img width="2564" height="1536" alt="Gemini_Generated_Image_7urlyp7urlyp7url" src="https://github.com/user-attachments/assets/b018204f-a95b-4f39-a104-1fda4432462f" />

`SpaceMV-ScAI Agent` is the agent module of the [SpaceMV-ScAI](https://github.com/tianxunweixiao/SpaceMV-ScAI/tree/main) platform. It handles natural-language interaction, task planning, tool invocation, result synthesis, and real-time frontend rendering. The module is built around `FastAPI + LangGraph + MCP + React/Vite`, supports both `LLM mode` and `Agent mode`, and can share account data, satellite business data, and SSO capability with the main ScAI platform.

This repository focuses on the Agent capability itself, including:

- LangGraph workflows for business QA and tool orchestration
- WebSocket-based streaming conversations and task-status updates
- MCP-based satellite query, chart generation, and extensible tool integration
- Session management, per-user model configuration, log routing, and frontend interaction

## **📑 Table Of Contents**

- [Core Modules](#-core-modules)
- [Architecture](#-architecture)
- [Features](#-features)
- [Quick Start](#-quick-start)
- [API Documentation](#-api-documentation)
- [Troubleshooting](#-troubleshooting)
- [Contribution Guide](#-contribution-guide)
- [License](#-license)
- [Contact](#-contact)
- [Todo](#-todo)

## **🧩 Core Modules**

SpaceMV-ScAI Agent consists of the following main modules:

| Module | Directory | Description |
| :--- | :--- | :--- |
| **Agent Backend Service** | `backend/app` | FastAPI service for auth, sessions, LLM configuration, MCP management, and WebSocket chat |
| **LangGraph Agent Workflow** | `backend/app/agent` | Implements the `Planner -> Executor -> Reflector -> Summarizer` execution pipeline |
| **MCP Tool Layer** | `backend/app/mcp_manager` / `backend/app/mcp_servers` | Manages stdio MCP services and built-in tools such as calculator, chart rendering, and satellite queries |
| **Storage And Runtime Config** | `backend/app/memory` / `backend/app/llm` | Handles session messages, per-user model settings, LLM providers, ClickHouse persistence, and runtime context |
| **Agent Frontend** | `frontend/src` | Login page, session sidebar, real-time chat area, execution plan panel, model selector, and parameter settings |

## **🏗 Architecture**

### **Directory Structure**

```text
SpaceMV-ScAI Agent/
├── backend/                         # FastAPI agent backend
│   ├── app/
│   │   ├── main.py                  # App entry and route registration
│   │   ├── api/                     # Auth, session, LLM, MCP, and WebSocket APIs
│   │   ├── agent/                   # LangGraph graph, nodes, prompts, artifact management
│   │   ├── llm/                     # Multi-provider LLM factory and runtime context
│   │   ├── memory/                  # ClickHouse storage layer and memory fallback
│   │   ├── mcp_manager/             # MCP service manager
│   │   ├── mcp_servers/             # Built-in MCP tool servers
│   │   ├── utils/                   # Token, password, reasoning-filter helpers
│   │   └── logging_config.py        # Shared and per-user logging setup
│   ├── config.yaml                  # MCP service configuration
│   ├── .env.example                 # Backend environment example
│   ├── run.py                       # Local startup script
│   └── Dockerfile                   # Backend container build file
├── frontend/                        # React + Vite frontend
│   ├── src/
│   │   ├── components/              # Login, sidebar, chat area
│   │   ├── hooks/                   # WebSocket connection logic
│   │   ├── stores/                  # Zustand state management
│   │   ├── utils/                   # API/WS address and auth helpers
│   │   └── styles/                  # Global styles
│   └── Dockerfile                   # Frontend container build file
└── README.md
```

### **Technology Stack**

| Domain | Technology | Description |
| :--- | :--- | :--- |
| **Backend Framework** | **FastAPI** | REST APIs, WebSocket support, auto-generated docs |
| **Agent Orchestration** | **LangGraph** | Controls Planner/Executor/Reflector/Summarizer state transitions |
| **LLM Integration** | **LangChain** | Unified access to OpenAI, DeepSeek, Anthropic, and Ollama |
| **Tool Protocol** | **MCP / FastMCP** | Tool registration, invocation, and extension |
| **Database** | **ClickHouse** | Stores sessions, messages, user model settings, and reuses business tables |
| **Frontend** | **React 18 + Vite + Zustand** | Builds the Agent UI and real-time status rendering |
| **Visualization** | **React Markdown / Matplotlib** | Renders Markdown output and chart tool results |
| **Deployment** | **Docker** | Basic container build support for backend and frontend |

### **System Data Flow**

```mermaid
graph TD
    A[User / Main ScAI Platform] --> B[Agent Frontend]
    B -->|HTTP| C[FastAPI Backend]
    B -->|WebSocket| D[Chat Gateway]
    C --> E[Auth / Sessions / LLM Config API]
    D --> F[LangGraph Agent]
    F --> G[MCP Manager]
    G --> H[calculator]
    G --> I[draw_chart]
    G --> J[query_satellites]
    E <--> K[(ClickHouse)]
    J --> K
    K --> L[Shared Business Tables And Agent Tables]
```

### **Agent Execution Flow**

1. The frontend opens a WebSocket connection to `/ws/chat/{user_id}/{session_id}` with an access token.
2. The backend validates the user identity, session ownership, and account status, then loads the user-level model configuration.
3. In `LLM mode`, the backend directly streams the selected model response and filters hidden reasoning.
4. In `Agent mode`, LangGraph executes `Planner -> Executor -> Reflector -> Summarizer`:
   - `Planner` builds a task plan from the available tools
   - `Executor` runs MCP tools or direct LLM steps
   - `Reflector` decides whether to retry or re-plan when a step fails
   - `Summarizer` produces the final user-facing response and strips SQL, tool parameters, and internal execution details
5. Session messages, execution plans, and user settings are persisted to ClickHouse when available and rendered in real time on the frontend.

## **✨ Features**

### **1. Dual-Mode Conversation**

- **LLM mode**: direct chat with the selected model, with streaming output, model switching, and parameter tuning.
- **Agent mode**: automatic planning and step-by-step execution, with real-time task lists, statuses, and step-level reasoning shown in the UI.
- **Output filtering**: final visible responses are cleaned to remove chain-of-thought, SQL, code blocks, and internal execution details.

### **2. Auth, Sessions, And SSO**

- Username/password login: `POST /api/auth/login`
- ScAI platform SSO login: `POST /api/auth/scai-sso-login`
- Lightweight HMAC-SHA256 access token format
- Session creation, rename, delete, history replay, and per-user access isolation

### **3. Per-User Model Configuration**

- Stores default `provider/model` per user
- Stores per-user `temperature`, `max_tokens`, `top_p`, and `top_k`
- Built-in compatibility with:
  - `OpenAI`
  - `DeepSeek`
  - `Anthropic`
  - `Ollama`
- The frontend model selector reads available models from `LLM_MODELS_*`

### **4. MCP Tool Orchestration And Extension**

The repository currently includes three built-in MCP tool services:

| Service | Tools | Description |
| :--- | :--- | :--- |
| `calculator` | `add / subtract / multiply / divide / power` | Basic numeric operations |
| `chart` | `draw_chart` | Renders structured data into base64 Markdown images |
| `satellites_query` | `query_satellites` | Executes read-only SQL queries on satellite-related business tables, capped at 500 rows by default |

It also supports:

- Preloading MCP services from `backend/config.yaml`
- Dynamically registering stdio MCP services via `/api/mcp/services`
- Persisting task artifacts and resolving previous-step outputs via `$ref / $from`

### **5. Satellite Business Data Capability**

- Built-in `NL2SQL` generation that converts natural-language questions into read-only SQL for `satellites`-related tables
- Query tool restrictions:
  - only `SELECT / WITH`
  - no DDL / DML
  - only `satellites / constellations / sensor_paras`
  - automatic outer `LIMIT` to keep result sets bounded

### **6. Observability And Logging**

- Shared backend log at `backend/logs/backend.log`
- Per-user logs at `backend/logs/users/{user_id}.log`
- Both HTTP and WebSocket paths bind user context into logs for easier troubleshooting and auditing

## **🚀 Quick Start**

### **Prerequisites**

- **Python 3.10+**, recommended `Python 3.12`
- **Node.js 18+**, recommended `Node.js 20`
- A reachable **ClickHouse** instance
- At least one available **LLM service**: OpenAI, DeepSeek, Anthropic, or Ollama
- If satellite queries are enabled, the following shared or pre-created business tables are required:
  - `account`
  - `satellites`
  - `constellations`
  - `sensor_paras`

> Note: this repository auto-initializes Agent-owned tables such as `sessions`, `messages`, `user_llm_settings`, and `llm_providers`, but it does not create `account` or the satellite business tables.

### **1. Start The Backend**

```bash
cd backend

# Copy the environment template
cp .env.example .env

# Install dependencies
pip install -r requirements.txt

# Start the development server
python run.py
```

The backend listens on port `8000` by default. You can also start it directly with:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### **2. Configure Backend Environment Variables**

Edit `backend/.env` and provide at least the following values:

```ini
# ===== Configure at least one LLM provider =====
DEEPSEEK_API_KEY=your_deepseek_key
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1

OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1

ANTHROPIC_API_KEY=

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_KEEP_ALIVE=30m

# ===== Frontend model selector depends on these lists =====
LLM_MODELS_DEEPSEEK=deepseek-chat,deepseek-reasoner
LLM_MODELS_OPENAI=gpt-4o-mini,gpt-4.1
LLM_MODELS_ANTHROPIC=claude-3-5-sonnet-20241022
LLM_MODELS_OLLAMA=qwen2.5:7b,llama3.1:8b

DEFAULT_LLM_PROVIDER=deepseek
DEFAULT_LLM_MODEL=deepseek-chat

# ===== ClickHouse =====
CLICKHOUSE_HOST=localhost
CLICKHOUSE_PORT=9000
CLICKHOUSE_USER=default
CLICKHOUSE_PASSWORD=your_password
CLICKHOUSE_DATABASE=scai_agent

# ===== Agent Auth =====
AUTH_SECRET_KEY=replace-with-a-random-secret
AUTH_TOKEN_EXPIRE_HOURS=24

# ===== MCP =====
MCP_PYTHON_PATH=

# ===== Optional chart font =====
SCAI_CHART_FONT_PATH=
```

Notes:

- If `LLM_MODELS_*` is not configured, the frontend model selector will be empty, although the backend can still use the default model.
- If `MCP_PYTHON_PATH` is empty, the backend uses its current Python interpreter.
- If the runtime environment lacks Chinese fonts, the chart tool can load one via `SCAI_CHART_FONT_PATH`.

### **3. Configure MCP Services**

`backend/config.yaml` already registers the built-in tools:

```yaml
mcp_servers:
  - name: "calculator"
    transport: "stdio"
    command: "python"
    args: ["-m", "app.mcp_servers.calculator"]

  - name: "chart"
    transport: "stdio"
    command: "python"
    args: ["-m", "app.mcp_servers.chart"]

  - name: "satellites_query"
    transport: "stdio"
    command: "python"
    args: ["-m", "app.mcp_servers.satellites_query"]
```

The current implementation only supports `stdio` transport.

### **4. Start The Frontend**

```bash
cd frontend

# Install dependencies
npm install

# Start the development server
npm run dev -- --host
```

The frontend listens on port `5173` by default. In development mode, `vite.config.ts` already proxies:

- `/api` -> `http://127.0.0.1:8000`
- `/ws` -> `ws://127.0.0.1:8000`

If the frontend and backend are not served from the same origin, configure:

```ini
VITE_API_URL=http://your-backend-host:8000
VITE_WS_URL=ws://your-backend-host:8000
```

### **5. ScAI SSO Integration**

The frontend can bootstrap login from URL query parameters:

```text
?source=scai&scai_user=<urlencoded-json>
```

The `scai_user` JSON may include:

```json
{
  "id": "user_id",
  "name": "user_name",
  "email": "user@example.com",
  "authToken": "upstream_token"
}
```

The backend resolves or auto-creates the Agent-side account from `user_id / name / email`, then issues an Agent access token.

### **6. Docker Build**

Backend image:

```bash
cd backend
docker build -t scai-agent-backend .
```

Frontend image:

```bash
cd frontend
docker build -t scai-agent-frontend .
```

> The repository provides basic Dockerfiles, but does not currently include `docker-compose` or Kubernetes manifests. Startup commands are usually controlled by the upper deployment layer.

## **📘 API Documentation**

After the backend starts, the auto-generated Swagger docs are available at:

- **Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check**: [http://localhost:8000/api/health](http://localhost:8000/api/health)

### **Main Endpoints**

| Category | Path | Description |
| :--- | :--- | :--- |
| **Auth** | `/api/auth/login` | Username/password login |
| **Auth** | `/api/auth/scai-sso-login` | ScAI SSO login |
| **Sessions** | `/api/sessions` | List and create sessions |
| **Sessions** | `/api/sessions/{session_id}` | Get, rename, and delete sessions |
| **Model Config** | `/api/llm/config` | Read and update the user's default model |
| **Model Params** | `/api/llm/params` | Read and update user LLM parameters |
| **Model List** | `/api/llm/models` | Fetch available models for the frontend selector |
| **MCP Services** | `/api/mcp/services` | MCP service list, create, reconnect, and delete |
| **MCP Tools** | `/api/mcp/tools` | List all currently available tools |
| **Provider Management** | `/api/llm/providers/providers` | CRUD and connectivity test for custom providers |
| **WebSocket** | `/ws/chat/{user_id}/{session_id}?token=...` | Main streaming chat endpoint |

### **WebSocket Message Types**

The backend pushes the following message types to the frontend:

- `status`: current execution state such as `planning / executing / answering / reflecting / summarizing / completed`
- `plan`: the execution plan generated by the Agent
- `task_update`: status update for one task
- `message_chunk`: streamed text fragment
- `message`: full response
- `error`: error details

The frontend mainly sends:

- `message`: a user message, optionally with `agent_mode`
- `cancel`: cancel current execution

## **🛠 Troubleshooting**

| Problem | Possible Causes And Checks |
| :--- | :--- |
| **Login returns 401 / 503** | 1. Check `CLICKHOUSE_*` settings. 2. Confirm the shared `account` table exists and contains valid users. 3. If using SSO, make sure `name` is not empty. |
| **Frontend model list is empty** | 1. Check whether `LLM_MODELS_*` is set in `.env`. 2. Verify `/api/llm/models` is reachable. 3. Check the provider API key and base URL. |
| **No tools available in Agent mode** | 1. Confirm `backend/config.yaml` exists. 2. Check whether `MCP_PYTHON_PATH` points to a valid interpreter. 3. Inspect `/api/health` and verify `mcp_tools_count` is not 0. |
| **Satellite queries fail** | 1. Confirm `satellites / constellations / sensor_paras` exist in ClickHouse. 2. Make sure the query is read-only. 3. Check whether generated SQL matches the actual schema. |
| **Chinese text is broken in charts** | 1. Install Chinese fonts in the runtime. 2. Set `SCAI_CHART_FONT_PATH`. 3. On Linux, `Noto Sans CJK SC` or `WenQuanYi Zen Hei` is recommended. |
| **WebSocket disconnects frequently** | 1. Check whether the token has expired. 2. Confirm the `session_id` exists and belongs to the current user. 3. Verify `VITE_WS_URL` is correct. |
| **Session history is lost** | 1. Check whether the `sessions/messages` tables were created successfully. 2. If ClickHouse is unavailable, some features fall back to in-memory mode and will not survive a restart. |

## **🧑‍💻 Contribution Guide**

Contributions to SpaceMV-ScAI Agent are welcome. Recommended conventions:

1. **Keep backend responsibilities clear**: prefer the separation `api -> agent/llm/memory/mcp -> utils`.
2. **Update prompts when Agent behavior changes**: templates are under `backend/app/agent/prompts/templates/`.
3. **When adding an MCP tool**:
   - implement the server under `backend/app/mcp_servers/`
   - register it in `backend/config.yaml`, or attach it dynamically via `/api/mcp/services`
4. **Keep frontend state in Zustand**: session, message, and task state should flow through `frontend/src/stores/chatStore.ts`.
5. **Be careful with shared business tables**: `account` and satellite-related tables are not exclusive to this repository, so compatibility with the main platform must be considered before changing them.

## **📄 License**

This module is intended to be used as the Agent component of the ScAI platform. The effective license policy should follow the main project. If this repository is published independently, the license declaration in the main project or release repository should be treated as authoritative.

## **📫 Contact**

For integration, issue reporting, or business collaboration, contact the project maintainers:

- **Email**: code@spacemv.com
- **Note**: if this module is used as a submodule of the main platform, it is recommended to submit issues through the main project repository or internal platform.

## **✅ Todo**

- [ ] Add more business-oriented MCP tools for satellite analysis and workflow orchestration
- [ ] Provide full container orchestration and Kubernetes deployment examples
- [ ] Strengthen multi-tenant authorization, auditing, and finer-grained access isolation
- [ ] Improve automated tests, API examples, and end-to-end integration documentation
