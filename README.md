# **SpaceMV-ScAI Agent: 星座智能管理平台 Agent 模块**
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

`SpaceMV-ScAI Agent` 是[SpaceMV-ScAI](https://github.com/tianxunweixiao/SpaceMV-ScAI/tree/main)平台的智能体模块，负责承接自然语言交互、任务规划、工具调用、结果汇总与前端实时展示。该模块以 `FastAPI + LangGraph + MCP + React/Vite` 为核心技术栈，支持 `LLM 模式` 与 `Agent 模式` 双通道对话，可与 ScAI 主平台共享账号体系、卫星业务数据与单点登录能力。

当前仓库聚焦于 Agent 能力本身，包括：

- 面向业务问答与工具编排的 LangGraph 工作流
- 基于 WebSocket 的流式对话与任务状态回传
- 基于 MCP 的卫星查询、图表绘制与扩展工具接入
- 会话管理、用户级模型配置、日志分流与前端交互界面

## **📑 目录**

- [核心模块](#-核心模块)
- [技术架构](#-技术架构)
- [功能特性](#-功能特性)
- [快速开始](#-快速开始)
- [API 文档](#-api-文档)
- [故障排除](#-故障排除)
- [贡献指南](#-贡献指南)
- [许可证](#-许可证)
- [联系方式](#-联系方式)
- [待办事项](#-待办事项)

## **🧩 核心模块**

SpaceMV-ScAI Agent 由以下核心模块组成：

| 模块 | 目录 | 说明 |
| :--- | :--- | :--- |
| **Agent 后端服务** | `backend/app` | 基于 FastAPI 提供认证、会话、LLM 配置、MCP 管理与 WebSocket 对话入口 |
| **LangGraph Agent 工作流** | `backend/app/agent` | 实现 `Planner -> Executor -> Reflector -> Summarizer` 的任务编排与结果汇总 |
| **MCP 工具层** | `backend/app/mcp_manager` / `backend/app/mcp_servers` | 管理 stdio MCP 服务，并内置计算器、图表绘制、卫星查询等工具 |
| **存储与运行时配置** | `backend/app/memory` / `backend/app/llm` | 管理会话消息、用户模型参数、LLM Provider、ClickHouse 持久化与运行时上下文 |
| **Agent 前端** | `frontend/src` | 提供登录、会话侧栏、实时聊天区、任务计划面板、模型切换与参数设置界面 |

## **🏗 技术架构**

### **目录结构**

```text
SpaceMV-ScAI Agent/
├── backend/                         # FastAPI Agent 后端
│   ├── app/
│   │   ├── main.py                  # 应用入口与路由注册
│   │   ├── api/                     # 认证、会话、LLM、MCP、WebSocket API
│   │   ├── agent/                   # LangGraph 状态图、节点、提示词、工件管理
│   │   ├── llm/                     # 多 LLM Provider 工厂与运行时上下文
│   │   ├── memory/                  # ClickHouse 存储层与内存回退
│   │   ├── mcp_manager/             # MCP 服务管理器
│   │   ├── mcp_servers/             # 内置 MCP 工具服务
│   │   ├── utils/                   # Token、密码、推理过滤等工具
│   │   └── logging_config.py        # 公共日志与用户级日志配置
│   ├── config.yaml                  # MCP 服务配置
│   ├── .env.example                 # 后端环境变量示例
│   ├── run.py                       # 本地启动脚本
│   └── Dockerfile                   # 后端镜像构建文件
├── frontend/                        # React + Vite 前端
│   ├── src/
│   │   ├── components/              # 登录、侧栏、聊天区域
│   │   ├── hooks/                   # WebSocket 连接逻辑
│   │   ├── stores/                  # Zustand 会话状态管理
│   │   ├── utils/                   # API/WS 地址与认证存储工具
│   │   └── styles/                  # 全局样式
│   └── Dockerfile                   # 前端镜像构建文件
└── README.md
```

### **技术栈**

| 领域 | 技术选型 | 说明 |
| :--- | :--- | :--- |
| **后端框架** | **FastAPI** | 提供 REST API、WebSocket、自动文档 |
| **Agent 编排** | **LangGraph** | 管理 Planner/Executor/Reflector/Summarizer 状态流转 |
| **LLM 接入** | **LangChain** | 统一封装 OpenAI、DeepSeek、Anthropic、Ollama |
| **工具协议** | **MCP / FastMCP** | 管理工具注册、调用与扩展 |
| **数据库** | **ClickHouse** | 存储会话、消息、用户模型配置，并复用业务表 |
| **前端** | **React 18 + Vite + Zustand** | 构建 Agent 交互界面与实时状态展示 |
| **可视化** | **React Markdown / Matplotlib** | 展示 Markdown 结果与图表工具输出 |
| **部署** | **Docker** | 提供前后端基础镜像构建能力 |

### **系统数据流**

```mermaid
graph TD
    A[用户 / ScAI 主平台] --> B[Agent Frontend]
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
    K --> L[共享业务表与 Agent 表]
```

### **Agent 执行链**

1. 前端向 `/ws/chat/{user_id}/{session_id}` 发起 WebSocket 连接，并携带访问令牌。
2. 后端校验用户身份、会话归属与账号状态，载入用户级模型配置。
3. 若为 `LLM 模式`，直接调用选定模型进行流式回复，并过滤隐藏推理内容。
4. 若为 `Agent 模式`，LangGraph 按 `Planner -> Executor -> Reflector -> Summarizer` 顺序执行：
   - `Planner` 结合可用工具生成任务计划
   - `Executor` 调用 MCP 工具或直接调用 LLM 执行步骤
   - `Reflector` 在步骤失败时决定重试或重新规划
   - `Summarizer` 输出面向用户的最终回答
5. 会话消息、任务计划与用户参数按需落入 ClickHouse，并在前端实时展示。

## **✨ 功能特性**

### **1. 双模式智能对话**

- **LLM 模式**：直接面向模型问答，支持流式输出、模型切换与参数调优。
- **Agent 模式**：自动生成计划并逐步执行任务，前端实时展示任务列表、状态和步骤级思考过程。
- **结果安全过滤**：对最终用户可见内容做推理链、SQL、代码块和中间执行细节清洗。

### **2. 认证、会话与 SSO 接入**

- 支持账号密码登录：`POST /api/auth/login`
- 支持 ScAI 主平台单点登录：`POST /api/auth/scai-sso-login`
- 访问令牌采用轻量 HMAC-SHA256 签名格式
- 会话支持创建、重命名、删除、历史回放与按用户隔离访问

### **3. 用户级模型配置**

- 支持按用户保存默认 `provider/model`
- 支持按用户保存 `temperature`、`max_tokens`、`top_p`、`top_k`
- 内置兼容：
  - `OpenAI`
  - `DeepSeek`
  - `Anthropic`
  - `Ollama`
- 前端模型下拉框直接读取后端配置的 `LLM_MODELS_*` 列表

### **4. MCP 工具编排与扩展**

当前内置 3 个 MCP 工具服务：

| 服务 | 工具 | 说明 |
| :--- | :--- | :--- |
| `calculator` | `add / subtract / multiply / divide / power` | 基础数值计算 |
| `chart` | `draw_chart` | 将结构化数据渲染为 Markdown 可显示的 base64 图片 |
| `satellites_query` | `query_satellites` | 对卫星业务表执行只读 SQL 查询，默认最多返回 500 行 |

同时支持：

- 通过 `backend/config.yaml` 预置 MCP 服务
- 通过 `/api/mcp/services` 动态注册 stdio MCP 服务

### **5. 面向卫星业务的数据能力**

- 内置 `NL2SQL` 生成器，将自然语言问题转换为 `satellites` 相关只读 SQL
- 查询工具强制限制：
  - 仅允许 `SELECT / WITH`
  - 禁止 DDL / DML
  - 仅允许访问 `satellites / constellations / sensor_paras`
  - 自动外包 `LIMIT`，避免大结果集失控

### **6. 可观测性与日志**

- 公共日志写入 `backend/logs/backend.log`
- 用户级日志按 `backend/logs/users/{user_id}.log` 分流
- HTTP 与 WebSocket 链路均绑定用户上下文，便于排障与审计

## **🚀 快速开始**

### **前置条件**

- **Python 3.10+**，推荐 `Python 3.12`
- **Node.js 18+**，推荐 `Node.js 20`
- 可访问的 **ClickHouse** 实例
- 至少一个可用的 **LLM 服务**（OpenAI / DeepSeek / Anthropic / Ollama）
- 若启用卫星业务查询，需要共享或预先准备以下业务表(优先启动ScAI backend(https://github.com/tianxunweixiao/SpaceMV-ScAI-backend/blob/main/README.md))：
  - `account`
  - `satellites`
  - `constellations`
  - `sensor_paras`

> 注意：本仓库会自动初始化 `sessions`、`messages`、`user_llm_settings`、`llm_providers` 等 Agent 自身表，但不会自动创建 `account` 与卫星业务表。

### **1. 启动后端**

```bash
cd backend

# 复制环境变量模板
cp .env.example .env

# 安装依赖
pip install -r requirements.txt

# 启动开发服务
python run.py
```

后端默认监听 `8000` 端口，也可直接使用：

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### **2. 配置后端环境变量**

编辑 `backend/.env`，至少补充以下配置：

```ini
# ===== 选择至少一个可用 LLM =====
DEEPSEEK_API_KEY=your_deepseek_key
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1

OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1

ANTHROPIC_API_KEY=

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_KEEP_ALIVE=30m

# ===== 前端模型选择器依赖此处声明模型列表 =====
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
CLICKHOUSE_DATABASE=xingzuo

# ===== Agent Auth =====
AUTH_SECRET_KEY=replace-with-a-random-secret
AUTH_TOKEN_EXPIRE_HOURS=24

# ===== MCP =====
MCP_PYTHON_PATH=

# ===== 可选：图表中文字体 =====
SCAI_CHART_FONT_PATH=
```

说明：

- 若 `LLM_MODELS_*` 未配置，前端模型下拉框将为空，但后端仍可使用默认模型。
- `MCP_PYTHON_PATH` 留空时，会自动使用后端当前 Python 解释器。
- 若部署环境缺少中文字体，图表工具可通过 `SCAI_CHART_FONT_PATH` 指定字体文件。

### **3. 配置 MCP 服务**

默认 `backend/config.yaml` 已注册内置工具：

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

当前实现仅支持 `stdio` 方式的 MCP 服务。

### **4. 启动前端**

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务
npm run dev -- --host
```

默认前端监听 `5173` 端口，开发模式下 `vite.config.ts` 已代理：

- `/api` -> `http://127.0.0.1:8000`
- `/ws` -> `ws://127.0.0.1:8000`

若前后端不在同一域名下，可在前端额外配置：

```ini
VITE_API_URL=http://your-backend-host:8000
VITE_WS_URL=ws://your-backend-host:8000
```

### **5. ScAI SSO 集成**

前端支持通过 URL Query 触发主平台 SSO 登录：

```text
?source=scai&scai_user=<urlencoded-json>
```

其中 `scai_user` JSON 可包含：

```json
{
  "id": "user_id",
  "name": "user_name",
  "email": "user@example.com",
  "authToken": "upstream_token"
}
```

后端会根据 `user_id / name / email` 解析或自动创建 Agent 侧账号记录，并签发 Agent 自身访问令牌。

### **6. Docker 构建**

后端镜像：

```bash
cd backend
docker build -t scai-agent-backend .
```

前端镜像：

```bash
cd frontend
docker build -t scai-agent-frontend .
```

> 当前仓库提供基础 Dockerfile，但未内置 `docker-compose` 或 K8s 编排文件，实际启动命令通常由上层部署系统控制。

## **📘 API 文档**

后端启动后，可访问自动生成的 Swagger 文档：

- **Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check**: [http://localhost:8000/api/health](http://localhost:8000/api/health)

### **主要接口**

| 类别 | 路径 | 说明 |
| :--- | :--- | :--- |
| **认证** | `/api/auth/login` | 账号密码登录 |
| **认证** | `/api/auth/scai-sso-login` | ScAI SSO 登录 |
| **会话** | `/api/sessions` | 会话列表与创建 |
| **会话** | `/api/sessions/{session_id}` | 会话详情、重命名、删除 |
| **模型配置** | `/api/llm/config` | 用户默认模型读写 |
| **模型参数** | `/api/llm/params` | 用户参数读写 |
| **模型列表** | `/api/llm/models` | 前端可选模型列表 |
| **MCP 服务** | `/api/mcp/services` | MCP 服务列表、创建、重连、删除 |
| **MCP 工具** | `/api/mcp/tools` | 当前所有可用工具 |
| **Provider 管理** | `/api/llm/providers/providers` | 自定义 Provider CRUD 与连通性测试 |
| **WebSocket** | `/ws/chat/{user_id}/{session_id}?token=...` | 主对话流式接口 |

### **WebSocket 消息类型**

服务端会向前端推送以下消息：

- `status`: 当前执行状态，如 `planning / executing / answering / reflecting / summarizing / completed`
- `plan`: Agent 规划出的任务列表
- `task_update`: 单个任务状态更新
- `message_chunk`: 流式文本分片
- `message`: 完整回答
- `error`: 错误信息

客户端主要发送：

- `message`: 发送用户消息，可带 `agent_mode`
- `cancel`: 中止当前执行

## **🛠 故障排除**

| 问题 | 可能原因与排查方式 |
| :--- | :--- |
| **登录返回 401 / 503** | 1. 检查 `CLICKHOUSE_*` 配置是否正确。2. 确认共享 `account` 表存在且含有效用户。3. 若使用 SSO，检查传入 `name` 是否为空。 |
| **前端模型列表为空** | 1. 检查 `.env` 中是否配置 `LLM_MODELS_*`。2. 确认后端 `/api/llm/models` 可访问。3. 检查所选 Provider 的 API Key / Base URL。 |
| **Agent 模式没有可用工具** | 1. 检查 `backend/config.yaml` 是否存在。2. 检查 `MCP_PYTHON_PATH` 是否可执行。3. 查看 `/api/health` 中 `mcp_tools_count` 是否为 0。 |
| **卫星查询失败** | 1. 确认 ClickHouse 中存在 `satellites / constellations / sensor_paras`。2. 确认查询为只读 SQL。3. 检查模型生成 SQL 是否与当前表结构一致。 |
| **图表中文乱码或缺字** | 1. 容器内安装中文字体。2. 设置 `SCAI_CHART_FONT_PATH`。3. 在 Linux 下建议使用 `Noto Sans CJK SC` 或 `WenQuanYi Zen Hei`。 |
| **WebSocket 频繁断开** | 1. 检查 token 是否过期。2. 确认 `session_id` 存在且属于当前用户。3. 检查前端 `VITE_WS_URL` 是否配置正确。 |
| **会话历史丢失** | 1. 检查 `sessions/messages` 表是否成功建表。2. 若 ClickHouse 不可用，部分能力会退回内存模式，重启后不会保留。 |

## **🧑‍💻 贡献指南**

欢迎继续完善 SpaceMV-ScAI Agent。建议遵循以下约定：

1. **后端分层保持清晰**：优先遵循 `api -> agent/llm/memory/mcp -> utils` 的职责边界。
2. **新增 Agent 行为时同步更新提示词**：相关模板位于 `backend/app/agent/prompts/templates/`。
3. **新增 MCP 工具时**：
   - 在 `backend/app/mcp_servers/` 下实现服务
   - 在 `backend/config.yaml` 中注册，或通过 `/api/mcp/services` 动态接入
4. **前端状态统一走 Zustand**：会话、消息、任务状态尽量经由 `frontend/src/stores/chatStore.ts` 管理。
5. **涉及共享业务表的改动需谨慎**：`account` 与卫星相关表并非本仓库独占，变更前需确认与主平台兼容性。

## **📄 许可证**

本模块作为 ScAI 平台 Agent 组件使用，许可证策略建议与主项目保持一致。若用于独立发布，请以主项目或发布仓库中的许可证声明为准。

## **📫 联系方式**

如需对接、反馈问题或进行业务合作，可联系项目维护团队：

- **Email**: code@spacemv.com
- **说明**: 若本模块作为主项目子模块使用，建议统一在主项目仓库或内部平台提交问题单。

更多信息可关注公司微信公众号：

<img width="106" height="106" alt="image" src="https://github.com/user-attachments/assets/69a02ad0-422c-422a-bf5f-9b7890cf31ab" />

## **✅ 待办事项**

- [ ] 接入更多业务型 MCP 工具，扩展卫星分析与任务编排能力
- [ ] 完善自动化测试、接口示例与端到端联调文档
