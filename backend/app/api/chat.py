"""WebSocket chat API."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agent.graph import build_agent_graph
from app.agent.state import AgentState
from app.agent.prompts.loader import render_prompt
from app.llm.factory import LLMFactory
from app.llm.runtime_context import set_llm_runtime_context, reset_llm_runtime_context
from app.logging_config import bind_user_log_context, reset_user_log_context
from app.mcp_manager.manager import mcp_manager
from app.memory.account import account_manager
from app.memory.session import session_store
from app.memory.user_llm_config import user_llm_config_store
from app.utils.auth_token import verify_access_token
from app.utils.reasoning import StreamReasoningFilter, extract_reasoning_text, strip_reasoning_text

router = APIRouter()
logger = logging.getLogger(__name__)

_STRICT_THINK_START_RE = re.compile(r"<(?:think|analysis)>", re.IGNORECASE)
_STRICT_THINK_END_RE = re.compile(r"</(?:think|analysis)>", re.IGNORECASE)
_STRICT_THINK_BLOCK_RE = re.compile(
    r"<(?:think|analysis)>[\s\S]*?</(?:think|analysis)>",
    re.IGNORECASE,
)
_STRICT_ANSWER_CUE_RE = re.compile(
    "(?:\\u6700\\u7ec8\\u7b54\\u6848|\\u7b54\\u6848|\\u7ed3\\u8bba|\\u56de\\u590d|\\u8f93\\u51fa|final answer|answer)\\s*[:\\uff1a]\\s*",
    re.IGNORECASE,
)
_STRICT_REASONING_LEAD_RE = re.compile(
    "^[\\s]*(?:\\u601d\\u8003|\\u63a8\\u7406|\\u5206\\u6790|\\u8ba9\\u6211|\\u5148\\u5206\\u6790|chain of thought|reasoning|analysis|let me think|i need to|first[,:\\s])",
    re.IGNORECASE,
)


def strict_visible_answer_text(raw_text: str) -> str:
    """Best-effort local strict filter used by legacy fallback path."""
    content = str(raw_text or "")
    if not content:
        return ""

    content = _STRICT_THINK_BLOCK_RE.sub("", content)
    end_match = _STRICT_THINK_END_RE.search(content)
    if end_match:
        content = content[end_match.end() :]
    else:
        start_match = _STRICT_THINK_START_RE.search(content)
        if start_match:
            content = content[: start_match.start()]

    content = _STRICT_THINK_START_RE.sub("", content)
    content = _STRICT_THINK_END_RE.sub("", content)
    content = content.strip()
    if not content:
        return ""

    answer_match = _STRICT_ANSWER_CUE_RE.search(content)
    if _STRICT_REASONING_LEAD_RE.search(content):
        if answer_match:
            content = content[answer_match.end() :].strip()
        else:
            parts = re.split(r"\n\s*\n", content, maxsplit=1)
            if len(parts) == 2 and parts[1].strip():
                content = parts[1].strip()
            else:
                return ""

    return content.strip()


def is_active_status(status: object) -> bool:
    if status == 1:
        return True
    if isinstance(status, str):
        normalized = status.strip().lower()
        return normalized in {"1", "active"}
    return False


def filter_reasoning(content: str) -> str:
    """Remove hidden reasoning and keep only user-facing answer."""
    answer = strip_reasoning_text(content)
    if answer == (content or "").strip():
        logger.debug("DirectLLM response has no detectable reasoning markers")
    else:
        logger.debug("DirectLLM reasoning stripped")
    return answer


def is_single_draw_tool_task(tasks: list[object]) -> bool:
    """Return True when planner generated exactly one draw-chart task."""
    if len(tasks) != 1:
        return False
    tool_name = str(getattr(tasks[0], "tool_name", "") or "").strip().lower()
    return tool_name in {"draw_chart", "chart"}


async def check_if_needs_tool(
    user_input: str,
    available_tools: list[str],
    user_id: Optional[str] = None,
) -> bool:
    """Ask LLM whether this query needs tool usage."""
    if not available_tools:
        return False

    llm = LLMFactory.create(user_id=user_id)
    tools_desc = "\n".join([f"- {tool}" for tool in available_tools])
    system_prompt = render_prompt("check_if_needs_tool", available_tools=tools_desc)

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"用户问题：{user_input}"),
    ]

    try:
        response = await llm.ainvoke(messages)
        result = strip_reasoning_text(str(response.content)).strip().lower()
        logger.debug("check_if_needs_tool result=%s", result)

        if result in {"true", "yes", "是", "需要"}:
            return True
        if result in {"false", "no", "否", "不需要"}:
            return False

        logger.warning("check_if_needs_tool parse failed, fallback to True")
        return True
    except Exception:
        logger.exception("check_if_needs_tool failed, fallback to True")
        return True


class ConnectionManager:
    """Manage active websocket sessions."""

    def __init__(self) -> None:
        self.active_connections: dict[str, WebSocket] = {}

    async def connect(self, session_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections[session_id] = websocket

    def disconnect(self, session_id: str) -> None:
        self.active_connections.pop(session_id, None)

    async def send_message(self, session_id: str, message: dict) -> None:
        connection = self.active_connections.get(session_id)
        if connection:
            await connection.send_json(message)

    async def broadcast(self, message: dict) -> None:
        for connection in self.active_connections.values():
            await connection.send_json(message)


manager = ConnectionManager()


@router.websocket("/chat/{user_id}/{session_id}")
async def websocket_chat(
    websocket: WebSocket,
    user_id: str,
    session_id: str,
    token: Optional[str] = Query(None, description="auth token"),
):
    """Main websocket endpoint."""
    log_token = bind_user_log_context("-")
    auth_log_token = None
    try:
        await websocket.accept()
        logger.info("WebSocket connect attempt: session_id=%s", session_id)

        if not token:
            await websocket.send_json({"type": "error", "message": "缺少认证令牌，请重新登录"})
            await websocket.close(code=1008, reason="missing_token")
            return

        token_payload = verify_access_token(token)
        if not token_payload:
            await websocket.send_json({"type": "error", "message": "认证令牌无效或已过期，请重新登录"})
            await websocket.close(code=1008, reason="auth_failed")
            return

        if token_payload.get("sub") != user_id:
            await websocket.send_json({"type": "error", "message": "认证用户与会话用户不匹配"})
            await websocket.close(code=1008, reason="user_mismatch")
            return

        auth_log_token = bind_user_log_context(user_id)

        try:
            account = await account_manager.get_account_by_id(user_id)
        except RuntimeError:
            logger.error("WebSocket denied: auth database unavailable user_id=%s", user_id)
            await websocket.send_json({"type": "error", "message": "认证数据库不可用，请稍后重试"})
            await websocket.close(code=1011, reason="auth_db_unavailable")
            return

        if not account:
            logger.warning("WebSocket denied: user not found")
            await websocket.send_json({"type": "error", "message": "用户不存在，请先登录"})
            await websocket.close(code=1008, reason="user_not_found")
            return

        if not is_active_status(account.get("status")):
            logger.warning("WebSocket denied: user status invalid status=%s", account.get("status"))
            await websocket.send_json({"type": "error", "message": "用户状态异常，请联系管理员"})
            await websocket.close(code=1008, reason="user_status_invalid")
            return

        manager.active_connections[session_id] = websocket

        session = await session_store.get_session(user_id=user_id, session_id=session_id)
        if not session:
            logger.warning("WebSocket denied: session not found session_id=%s", session_id)
            await websocket.send_json({"type": "error", "message": "会话不存在，请刷新页面或创建新会话"})
            await websocket.close(code=1000, reason="session_not_found")
            return

        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "message":
                user_content = str(data.get("content", "")).strip()
                if not user_content:
                    continue

                agent_mode = bool(data.get("agent_mode", False))
                await session_store.add_message(user_id, session_id, "user", user_content)
                user_runtime = await user_llm_config_store.get_user_config(user_id)
                llm_runtime_token = set_llm_runtime_context(user_runtime)
                try:
                    if agent_mode:
                        await run_agent(user_id, session_id, user_content, websocket)
                    else:
                        await run_direct_llm(user_id, session_id, user_content, websocket)
                finally:
                    reset_llm_runtime_context(llm_runtime_token)

            elif msg_type == "cancel":
                await websocket.send_json({"type": "status", "status": "cancelled"})

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: session_id=%s", session_id)
        manager.disconnect(session_id)
    except Exception:
        logger.exception("WebSocket error: session_id=%s", session_id)
        manager.disconnect(session_id)
    finally:
        if auth_log_token is not None:
            reset_user_log_context(auth_log_token)
        reset_user_log_context(log_token)


async def run_agent(user_id: str, session_id: str, user_input: str, websocket: WebSocket):
    """Run agent mode and stream state updates."""
    log_token = bind_user_log_context(user_id)
    has_stream_output = False
    streamed_answer = ""

    async def on_status_change(status: str, data: Optional[dict] = None):
        msg = {"type": "status", "status": status}
        if data:
            msg.update(data)
        await websocket.send_json(msg)

    async def on_plan_generated(tasks: list):
        await websocket.send_json(
            {
                "type": "plan",
                "tasks": [
                    {
                        "id": t.id,
                        "description": t.description,
                        "tool_name": t.tool_name,
                        "status": t.status,
                        "reasoning": str(getattr(t, "reasoning", "") or ""),
                    }
                    for t in tasks
                ],
            }
        )

    async def on_task_update(
        task_id: str,
        status: str,
        result: Optional[str] = None,
        reasoning: Optional[str] = None,
    ):
        await websocket.send_json(
            {
                "type": "task_update",
                "task_id": task_id,
                "status": status,
                "result": result,
                "reasoning": str(reasoning or ""),
            }
        )

    async def on_stream_chunk(content: str):
        nonlocal has_stream_output, streamed_answer
        chunk_text = str(content or "")
        if not chunk_text:
            return
        has_stream_output = True
        streamed_answer += chunk_text
        await websocket.send_json({"type": "message_chunk", "content": chunk_text})

    try:
        graph = build_agent_graph(
            on_status_change=on_status_change,
            on_plan_generated=on_plan_generated,
            on_task_update=on_task_update,
            on_stream_chunk=on_stream_chunk,
        )

        tools = mcp_manager.get_all_tools()
        conversation_history = await session_store.get_messages(session_id=session_id, user_id=user_id)

        initial_state: AgentState = {
            "session_id": session_id,
            "input": user_input,
            "conversation_history": conversation_history,
            "plan": None,
            "current_task_index": 0,
            "past_steps": [],
            "tool_calls": [],
            "artifacts": {},
            "final_response": "",
            "step_count": 0,
            "status": "planning",
            "available_tools": list(tools.keys()),
        }

        final_state = await graph.ainvoke(initial_state)
        final_response = filter_reasoning(str(final_state.get("final_response", "任务已完成")))

        if has_stream_output:
            if final_response.startswith(streamed_answer) and len(final_response) > len(streamed_answer):
                delta = final_response[len(streamed_answer) :]
                if delta:
                    streamed_answer += delta
                    await websocket.send_json({"type": "message_chunk", "content": delta})

        if final_response:
            await websocket.send_json(
                {
                    "type": "message",
                    "role": "assistant",
                    "content": final_response,
                    "timestamp": datetime.now().isoformat(),
                    "replace_stream": has_stream_output,
                }
            )

        tasks = []
        plan = final_state.get("plan")
        if plan and hasattr(plan, "tasks"):
            tasks = [
                {
                    "id": t.id,
                    "description": t.description,
                    "tool_name": t.tool_name,
                    "status": t.status,
                    "reasoning": str(getattr(t, "reasoning", "") or ""),
                }
                for t in plan.tasks
            ]

        await session_store.add_message(
            user_id=user_id,
            session_id=session_id,
            role="assistant",
            content=final_response,
            tasks=tasks if tasks else None,
        )

    except Exception as e:
        logger.exception("Agent execution failed")
        await websocket.send_json({"type": "error", "message": f"执行出错: {e}"})
        await session_store.add_message(
            user_id=user_id,
            session_id=session_id,
            role="assistant",
            content=f"执行出错: {e}",
        )
        await on_status_change("error", {"error": str(e)})
    finally:
        reset_user_log_context(log_token)


async def run_direct_llm(user_id: str, session_id: str, user_input: str, websocket: WebSocket):
    """Run direct LLM chat mode (without planner/executor)."""
    log_token = bind_user_log_context(user_id)
    has_stream_output = False
    streamed_answer = ""
    try:
        conversation_history = await session_store.get_messages(session_id=session_id, user_id=user_id)

        messages = []
        if conversation_history:
            for msg in conversation_history:
                if msg["role"] == "user":
                    messages.append(HumanMessage(content=msg["content"]))
                elif msg["role"] == "assistant":
                    messages.append(AIMessage(content=msg["content"]))

        messages.append(HumanMessage(content=user_input))

        llm = LLMFactory.create()
        await websocket.send_json({"type": "status", "status": "answering"})

        reasoning_filter = StreamReasoningFilter(
            plain_mode_buffer_chars=120,
            suspect_reasoning_hold_chars=4096,
            early_prefix_decision_chars=0,
        )
        full_response = ""

        async for chunk in llm.astream(messages):
            if hasattr(chunk, "content") and chunk.content:
                content_chunk = chunk.content
                full_response += content_chunk
                filtered_delta = reasoning_filter.feed(content_chunk)
                if filtered_delta:
                    has_stream_output = True
                    streamed_answer += filtered_delta
                    await websocket.send_json({"type": "message_chunk", "content": filtered_delta})

        final_response = reasoning_filter.finalize()
        if not final_response and full_response:
            final_response = filter_reasoning(full_response)

        final_response = filter_reasoning(final_response)
        reasoning_text = extract_reasoning_text(full_response)

        if has_stream_output:
            finalized_stream = reasoning_filter.finalize()
            if len(finalized_stream) > len(streamed_answer):
                delta = finalized_stream[len(streamed_answer) :]
                if delta:
                    streamed_answer += delta
                    await websocket.send_json({"type": "message_chunk", "content": delta})

            if final_response.startswith(streamed_answer) and len(final_response) > len(streamed_answer):
                delta = final_response[len(streamed_answer) :]
                if delta:
                    streamed_answer += delta
                    await websocket.send_json({"type": "message_chunk", "content": delta})

        if final_response:
            await websocket.send_json(
                {
                    "type": "message",
                    "role": "assistant",
                    "content": final_response,
                    "timestamp": datetime.now().isoformat(),
                    "replace_stream": has_stream_output,
                    "reasoning": reasoning_text,
                }
            )

        await session_store.add_message(
            user_id=user_id,
            session_id=session_id,
            role="assistant",
            content=final_response,
            reasoning=reasoning_text,
        )

        await websocket.send_json({"type": "status", "status": "completed"})

    except Exception as e:
        logger.exception("Direct LLM chat failed")
        await websocket.send_json({"type": "error", "message": f"对话出错: {e}"})
        await session_store.add_message(
            user_id=user_id,
            session_id=session_id,
            role="assistant",
            content=f"错误: {e}",
        )
        await websocket.send_json({"type": "status", "status": "error", "error": str(e)})
    finally:
        reset_user_log_context(log_token)
