"""
执行器节点

负责执行任务计划中的每个步骤。
"""

from __future__ import annotations

from datetime import datetime
import json
import logging
import re
import time
from typing import Any, Callable, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.artifacts import build_task_artifact, resolve_dynamic_args, upsert_artifact
from app.agent.prompts.loader import render_prompt
from app.agent.sql_generator import generate_satellites_sql
from app.agent.state import ToolCallRecord
from app.llm.factory import LLMFactory
from app.mcp_manager.manager import mcp_manager
from app.utils.reasoning import extract_reasoning_text, strip_reasoning_text

_SQL_START_RE = re.compile(r"^\s*(with|select)\b", re.IGNORECASE)
logger = logging.getLogger(__name__)


def resolve_tool_name(requested_tool_name: str) -> tuple[str, Optional[dict]]:
    """Resolve planner-provided name to an actual MCP tool name."""
    if not requested_tool_name:
        return requested_tool_name, None

    direct = mcp_manager.get_tool(requested_tool_name)
    if direct:
        return requested_tool_name, direct

    all_tools = mcp_manager.get_all_tools()
    normalized = requested_tool_name.strip()
    lower_name = normalized.lower()

    aliases = {
        "chart": "draw_chart",
        "satellites_query": "query_satellites",
    }
    alias_target = aliases.get(lower_name)
    if alias_target and alias_target in all_tools:
        return alias_target, all_tools[alias_target]

    ci_matches = [name for name in all_tools.keys() if name.lower() == lower_name]
    if len(ci_matches) == 1:
        matched = ci_matches[0]
        return matched, all_tools[matched]

    service_matches = [
        name
        for name, info in all_tools.items()
        if str(info.get("service", "")).lower() == lower_name
    ]
    if len(service_matches) == 1:
        matched = service_matches[0]
        return matched, all_tools[matched]

    return requested_tool_name, None


def normalize_tool_result(tool_result: Any) -> str:
    """Normalize MCP tool return value into plain text."""
    if tool_result is None:
        return ""

    if hasattr(tool_result, "content"):
        parts = []
        for item in getattr(tool_result, "content", []):
            text = getattr(item, "text", None)
            if text is not None:
                parts.append(str(text))
                continue
            if isinstance(item, str):
                parts.append(item)
            else:
                parts.append(str(item))
        if parts:
            return "\n".join(parts)

    return str(tool_result)


def _build_tool_call_arguments(
    raw_args: dict[str, Any],
    resolved_args: dict[str, Any],
) -> dict[str, Any]:
    if raw_args != resolved_args:
        return {
            "raw": raw_args,
            "resolved": resolved_args,
        }
    return resolved_args


def _normalize_text_arg(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (dict, list)):
        if not value:
            return ""
        try:
            return json.dumps(value, ensure_ascii=False)
        except Exception:
            return str(value).strip()
    return str(value).strip()


def _looks_like_sql(value: Any) -> bool:
    return bool(_SQL_START_RE.match(_normalize_text_arg(value)))


def _pick_first_non_empty(*values: Any) -> str:
    for value in values:
        text = _normalize_text_arg(value)
        if text:
            return text
    return ""


def _normalize_chart_type(value: Any, task_description: str, original_input: str) -> str:
    raw = _normalize_text_arg(value).lower()
    mapping = {
        "bar": "bar",
        "line": "line",
        "scatter": "scatter",
        "pie": "pie",
        "柱状图": "bar",
        "柱形图": "bar",
        "折线图": "line",
        "散点图": "scatter",
        "饼图": "pie",
    }
    if raw in mapping:
        return mapping[raw]

    context_text = f"{task_description} {original_input}"
    if "饼图" in context_text or "占比" in context_text:
        return "pie"
    if "折线图" in context_text or "趋势" in context_text:
        return "line"
    if "散点图" in context_text:
        return "scatter"
    return "bar"


def _build_draw_chart_args(
    resolved_tool_args: dict[str, Any],
    task_description: str,
    original_input: str,
) -> dict[str, Any]:
    x_value = (
        resolved_tool_args.get("x")
        if resolved_tool_args.get("x") is not None
        else resolved_tool_args.get("labels", resolved_tool_args.get("categories"))
    )
    y_value = (
        resolved_tool_args.get("y")
        if resolved_tool_args.get("y") is not None
        else resolved_tool_args.get("values", resolved_tool_args.get("counts"))
    )

    if x_value is None or y_value is None:
        raise ValueError("draw_chart 缺少 x 或 y 参数")

    chart_type = _normalize_chart_type(
        resolved_tool_args.get("chart_type", resolved_tool_args.get("type")),
        task_description=task_description,
        original_input=original_input,
    )
    title = _pick_first_non_empty(
        resolved_tool_args.get("title"),
        resolved_tool_args.get("chart_title"),
        task_description,
        original_input,
    )
    if len(title) > 80:
        title = title[:80]

    normalized = {
        "chart_type": chart_type,
        "title": title or "统计图",
        "x": x_value,
        "y": y_value,
    }

    xlabel = _pick_first_non_empty(
        resolved_tool_args.get("xlabel"),
        resolved_tool_args.get("x_label"),
        resolved_tool_args.get("xAxisLabel"),
    )
    ylabel = _pick_first_non_empty(
        resolved_tool_args.get("ylabel"),
        resolved_tool_args.get("y_label"),
        resolved_tool_args.get("yAxisLabel"),
    )
    if xlabel:
        normalized["xlabel"] = xlabel
    if ylabel:
        normalized["ylabel"] = ylabel

    return normalized


def _is_tool_failure_text(tool_name: str, result_text: str) -> bool:
    text = (result_text or "").strip()
    if not text:
        return False

    lower_name = (tool_name or "").strip().lower()
    lower_text = text.lower()
    if f"validation errors for call[{lower_name}]" in lower_text:
        return True
    if "missing required argument" in lower_text or "type=missing_argument" in lower_text:
        return True

    if lower_name == "query_satellites":
        return text.startswith("查询失败:")

    if lower_name == "draw_chart":
        return text.startswith("图表绘制失败") or text.startswith("图表工具不可用")

    return text.startswith("执行失败:") or text.startswith("ERROR:")


def _build_sql_request_text(
    resolved_tool_args: dict[str, Any],
    fallback_input: str,
    task_description: str,
) -> str:
    query_text = _normalize_text_arg(resolved_tool_args.get("query"))
    if query_text:
        return query_text

    extra_constraints = {
        k: v
        for k, v in resolved_tool_args.items()
        if k not in {"sql", "query"}
    }
    if extra_constraints:
        extra_text = _normalize_text_arg(extra_constraints)
        if fallback_input:
            return f"{fallback_input}\n补充约束参数: {extra_text}"
        return f"{task_description}\n补充约束参数: {extra_text}"

    return fallback_input or task_description


async def executor_node(
    state: dict,
    on_task_update: Optional[Callable] = None,
) -> dict:
    """Execute the next pending task."""
    logger.info("Executor running")

    plan = state.get("plan")
    if not plan or not plan.tasks:
        logger.debug("Executor no task to run")
        return {"status": "completed"}

    current_index = state.get("current_task_index", 0)
    pending_tasks = [t for t in plan.tasks if t.status == "pending"]

    if not pending_tasks:
        logger.debug("Executor all tasks completed")
        return {"status": "summarizing"}

    current_task = pending_tasks[0]
    logger.info("Executor task start: %s", current_task.description)

    current_task.status = "running"
    current_task.reasoning = ""
    if on_task_update:
        await on_task_update(current_task.id, "running", None, current_task.reasoning)

    start_time = time.time()
    result = ""
    error = None
    step_reasoning = ""

    artifacts_store = state.get("artifacts", {})
    raw_tool_args: dict[str, Any] = current_task.tool_args or {}
    resolved_tool_args: dict[str, Any] = raw_tool_args

    try:
        if current_task.tool_name:
            requested_tool_name = current_task.tool_name
            logger.info("Executor call tool: %s", requested_tool_name)

            resolved_tool_name, tool_info = resolve_tool_name(requested_tool_name)
            if resolved_tool_name != requested_tool_name:
                logger.debug(
                    "Executor tool alias resolved: %s -> %s",
                    requested_tool_name,
                    resolved_tool_name,
                )
                current_task.tool_name = resolved_tool_name

            if not tool_info:
                available = ", ".join(sorted(mcp_manager.get_all_tools().keys()))
                raise ValueError(
                    f"工具不存在: {requested_tool_name} (resolved={resolved_tool_name}). "
                    f"当前可用工具: {available}"
                )

            if not isinstance(raw_tool_args, dict):
                raise ValueError("tool_args 必须是对象(dict)")

            # Generic dynamic arg resolution for any tool.
            resolved = resolve_dynamic_args(raw_tool_args, artifacts_store)
            if not isinstance(resolved, dict):
                raise ValueError("解析后的 tool_args 必须是对象(dict)")
            resolved_tool_args = resolved

            if resolved_tool_args != raw_tool_args:
                logger.debug("Executor resolved tool args: %s", str(resolved_tool_args))

            if resolved_tool_name == "query_satellites":
                original_input = str(state.get("input", "")).strip()
                original_input_is_sql = _looks_like_sql(original_input)
                sql_arg = _normalize_text_arg(resolved_tool_args.get("sql"))
                query_arg = _normalize_text_arg(resolved_tool_args.get("query"))

                should_trust_direct_sql = (
                    _looks_like_sql(sql_arg)
                    and not query_arg
                    and original_input_is_sql
                )

                if should_trust_direct_sql:
                    resolved_tool_args = {"sql": sql_arg}
                elif original_input_is_sql and not query_arg and not sql_arg:
                    # 用户输入本身是 SQL，但 planner 未显式传递时，直接执行用户 SQL。
                    resolved_tool_args = {"sql": original_input}
                else:
                    # 自然语言问题或 planner 产出的 SQL 一律走统一 NL2SQL，确保使用 sql_gen_satellites 提示词。
                    request_text = _build_sql_request_text(
                        resolved_tool_args=resolved_tool_args,
                        fallback_input=original_input,
                        task_description=current_task.description,
                    )
                    generated_sql = await generate_satellites_sql(
                        user_input=request_text,
                        task_description=current_task.description,
                        conversation_history=state.get("conversation_history", []),
                        include_reasoning=True,
                    )
                    generated_sql_text, nl2sql_reasoning = generated_sql
                    resolved_tool_args = {"sql": generated_sql_text}
                    current_task.tool_args = {"sql": generated_sql_text}
                    step_reasoning = str(nl2sql_reasoning or "").strip()
                    logger.info("NL2SQL generated SQL: %s", generated_sql_text)

            if resolved_tool_name == "query_satellites" and resolved_tool_args.get("sql"):
                logger.info(
                    "NL2SQL SQL to execute: %s",
                    str(resolved_tool_args.get("sql", "")).strip(),
                )

            if resolved_tool_name == "draw_chart":
                resolved_tool_args = _build_draw_chart_args(
                    resolved_tool_args=resolved_tool_args,
                    task_description=current_task.description,
                    original_input=str(state.get("input", "")).strip(),
                )
                logger.debug("Chart tool args: %s", str(resolved_tool_args))

            tool_result = await mcp_manager.call_tool(
                resolved_tool_name,
                resolved_tool_args,
            )
            result = normalize_tool_result(tool_result)
            logger.debug("Executor tool result preview: %s", result[:400])

            if _is_tool_failure_text(resolved_tool_name, result):
                raise RuntimeError(result)

        else:
            llm = LLMFactory.create()

            original_input = state.get("input", "")
            conversation_history = state.get("conversation_history", [])

            history_text = ""
            if conversation_history:
                history_text = "\n\n".join(
                    [f"{msg['role']}: {msg['content']}" for msg in conversation_history]
                )

            system_prompt = render_prompt(
                "executor",
                task_description=current_task.description,
                tool_name="无",
                tool_args="无",
                original_input=original_input,
                conversation_history=history_text,
            )

            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=f"任务：{current_task.description}\n\n原始需求：{original_input}"),
            ]

            response = await llm.ainvoke(messages)
            raw_response = str(response.content)
            result = strip_reasoning_text(raw_response)
            step_reasoning = extract_reasoning_text(raw_response)

        current_task.status = "success"
        current_task.result = result
        current_task.reasoning = step_reasoning

    except Exception as e:
        error = str(e)
        current_task.status = "failed"
        current_task.error = error
        current_task.result = f"执行失败: {error}"
        current_task.reasoning = step_reasoning
        logger.exception("Executor task failed: %s", error)

    duration_ms = int((time.time() - start_time) * 1000)
    current_task.duration_ms = duration_ms

    artifact = build_task_artifact(
        task_id=current_task.id,
        tool_name=current_task.tool_name,
        raw_arguments=raw_tool_args,
        resolved_arguments=resolved_tool_args,
        result_text=str(current_task.result or ""),
        error=error,
        status=current_task.status,
    )
    updated_artifacts = upsert_artifact(artifacts_store, artifact)

    tool_call_args = (
        _build_tool_call_arguments(raw_tool_args, resolved_tool_args)
        if current_task.tool_name
        else {}
    )

    tool_call_record = ToolCallRecord(
        id=f"{current_task.tool_name or 'llm'}_{current_task.id}",
        tool_name=current_task.tool_name or "llm",
        arguments=tool_call_args,
        result=result[:1000] if result else None,
        error=error,
        duration_ms=duration_ms,
        timestamp=datetime.now().isoformat(),
    )

    if on_task_update:
        await on_task_update(
            current_task.id,
            current_task.status,
            current_task.result,
            current_task.reasoning,
        )

    logger.info("Executor task end: status=%s duration_ms=%s", current_task.status, duration_ms)

    existing_tool_calls = state.get("tool_calls", [])
    return_status = "executing" if not error else "reflecting"

    return {
        "plan": plan,
        "past_steps": [(current_task.description, result or error)],
        "tool_calls": existing_tool_calls + [tool_call_record],
        "artifacts": updated_artifacts,
        "current_task_index": current_index + 1,
        "step_count": state.get("step_count", 0) + 1,
        "status": return_status,
        "input": state.get("input", ""),
        "conversation_history": state.get("conversation_history", []),
    }
