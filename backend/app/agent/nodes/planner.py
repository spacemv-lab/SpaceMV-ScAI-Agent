"""
Planner node.

Analyze user intent and produce an executable task plan.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Callable, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agent.prompts.loader import render_field, render_prompt
from app.agent.state import AgentPlan, Task
from app.llm.factory import LLMFactory
from app.utils.reasoning import clean_for_structured_parse

logger = logging.getLogger(__name__)


def _extract_balanced_json_objects(text: str) -> list[str]:
    """Extract balanced JSON object substrings from text."""
    candidates: list[str] = []
    depth = 0
    start = -1
    in_string = False
    escape = False

    for idx, ch in enumerate(text):
        if in_string:
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == "\"":
                in_string = False
            continue

        if ch == "\"":
            in_string = True
            continue

        if ch == "{":
            if depth == 0:
                start = idx
            depth += 1
            continue

        if ch == "}":
            if depth == 0:
                continue
            depth -= 1
            if depth == 0 and start >= 0:
                candidates.append(text[start : idx + 1])
                start = -1

    return candidates


def _choose_plan_json(candidates: list[dict]) -> dict:
    """Prefer JSON that looks like a valid planner payload."""
    if not candidates:
        return {}

    # 1) Prefer objects with tasks list.
    for item in candidates:
        tasks = item.get("tasks")
        if isinstance(tasks, list):
            return item

    # 2) Otherwise first non-empty dict.
    for item in candidates:
        if item:
            return item

    return {}


def _schema_type_to_text(schema) -> str:
    if not isinstance(schema, dict):
        return "any"

    schema_type = schema.get("type")
    if isinstance(schema_type, list):
        schema_type = "|".join(str(t) for t in schema_type)

    if not schema_type and isinstance(schema.get("anyOf"), list):
        parts = [_schema_type_to_text(item) for item in schema.get("anyOf", [])]
        parts = [p for p in parts if p]
        return " | ".join(parts) if parts else "any"

    if schema_type == "array":
        item_type = _schema_type_to_text(schema.get("items", {}))
        return f"array<{item_type}>"

    return str(schema_type or "any")


def _format_parameters(parameters: dict) -> str:
    if not isinstance(parameters, dict):
        return "  参数: 无"

    properties = parameters.get("properties", {})
    required = set(parameters.get("required", [])) if isinstance(parameters.get("required"), list) else set()
    if not isinstance(properties, dict) or not properties:
        return "  参数: 无"

    lines = ["  参数:"]
    for name, schema in properties.items():
        schema = schema if isinstance(schema, dict) else {}
        type_text = _schema_type_to_text(schema)
        desc = str(schema.get("description", "")).strip()
        req = "必填" if name in required else "可选"
        if desc:
            lines.append(f"    - {name} ({type_text}, {req}): {desc}")
        else:
            lines.append(f"    - {name} ({type_text}, {req})")
    return "\n".join(lines)


def _format_output_schema(output_schema: dict) -> str:
    if not isinstance(output_schema, dict) or not output_schema:
        return "  返回: 见工具描述"
    return f"  返回: {_schema_type_to_text(output_schema)}"


def _format_tool_description(name: str, info: dict) -> str:
    description = str(info.get("description", "")).strip() or "无描述"
    parameters_text = _format_parameters(info.get("parameters", {}))
    output_text = _format_output_schema(info.get("output_schema", {}))
    return f"- **{name}**: {description}\n{parameters_text}\n{output_text}"


def extract_json_from_response(response_text: str) -> dict:
    """Extract JSON object from model output."""
    cleaned = clean_for_structured_parse(response_text)
    if not cleaned:
        return {}

    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        pass

    # Parse fenced json blocks first.
    for pattern in (
        r"```json\s*(\{[\s\S]*?\})\s*```",
        r"```\s*(\{[\s\S]*?\})\s*```",
    ):
        matches = re.findall(pattern, cleaned, re.IGNORECASE)
        parsed: list[dict] = []
        for m in matches:
            try:
                obj = json.loads(m)
                if isinstance(obj, dict):
                    parsed.append(obj)
            except Exception:
                continue
        chosen = _choose_plan_json(parsed)
        if chosen:
            return chosen

    # Extract balanced json objects from whole text.
    parsed_from_balanced: list[dict] = []
    for raw_obj in _extract_balanced_json_objects(cleaned):
        try:
            obj = json.loads(raw_obj)
            if isinstance(obj, dict):
                parsed_from_balanced.append(obj)
        except Exception:
            continue

    return _choose_plan_json(parsed_from_balanced)


def _default_plan(user_input: str, summary: str = "直接回答用户问题") -> AgentPlan:
    return AgentPlan(
        tasks=[
            Task(
                id="step_1",
                description="思考并回答用户问题",
                tool_name=None,
                tool_args={},
            )
        ],
        original_requirement=user_input,
        summary=summary,
    )


async def planner_node(
    state: dict,
    on_plan_generated: Optional[Callable] = None,
) -> dict:
    logger.info("Planner running")
    user_input = state.get("input", "")

    available_tools = state.get("available_tools", [])

    from app.mcp_manager.manager import mcp_manager

    all_tools = mcp_manager.get_all_tools()

    if available_tools and all_tools:
        tool_blocks = [
            _format_tool_description(name, info)
            for name, info in all_tools.items()
            if name in available_tools
        ]
        tools_desc = "\n".join(tool_blocks) if tool_blocks else "无可用工具"
    else:
        tools_desc = "无可用工具"

    llm = LLMFactory.create()

    existing_plan = state.get("plan")
    past_steps = state.get("past_steps", [])

    if not existing_plan or not existing_plan.tasks:
        conversation_history = state.get("conversation_history", [])
        history_messages = []
        for msg in conversation_history:
            if msg.get("role") == "user":
                history_messages.append(HumanMessage(content=str(msg.get("content", ""))))
            elif msg.get("role") == "assistant":
                history_messages.append(AIMessage(content=str(msg.get("content", ""))))

        system_prompt = render_prompt("planner_sys", available_tools=tools_desc)
        messages = [SystemMessage(content=system_prompt)]
        messages.extend(history_messages)
        messages.append(HumanMessage(content=user_input))
    else:
        steps_text = "\n".join(
            [
                f"- {desc}: {result[:200]}..." if len(str(result)) > 200 else f"- {desc}: {result}"
                for desc, result in past_steps
            ]
        )

        failed_tasks = [t for t in existing_plan.tasks if t.status == "failed"]
        error_info = "\n".join([f"- {t.description}: {t.error or t.result}" for t in failed_tasks])

        system_prompt = render_prompt("planner_sys", available_tools=tools_desc)
        replan_content = render_field(
            "planner_sys",
            "replan_prompt",
            past_steps=steps_text or "无",
            error_info=error_info or "无",
        )

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"原始需求：{user_input}\n\n{replan_content}"),
        ]

    try:
        response = await llm.ainvoke(messages)
        response_text = str(response.content)
        logger.debug("Planner raw response preview: %s", response_text[:800])

        json_data = extract_json_from_response(response_text)
        if not json_data:
            logger.warning("Planner JSON parse failed, fallback to default plan")
            plan_result = _default_plan(user_input)
        else:
            try:
                plan_result = AgentPlan(**json_data)
                plan_result.original_requirement = user_input
            except Exception as e:
                logger.warning("Planner build AgentPlan failed: %s", e)
                logger.debug("Planner parsed JSON: %s", json_data)
                plan_result = _default_plan(user_input)

        needs_planning = any(task.tool_name for task in plan_result.tasks)

        if not plan_result.tasks:
            plan_result = _default_plan(user_input)
            needs_planning = False

        for i, task in enumerate(plan_result.tasks):
            if not task.id:
                task.id = f"step_{i + 1}"
            task.status = "pending"

        if on_plan_generated and needs_planning:
            await on_plan_generated(plan_result.tasks)

        return {
            "plan": plan_result,
            "current_task_index": 0,
            "status": "executing" if needs_planning else "answering",
            "input": user_input,
            "conversation_history": state.get("conversation_history", []),
            "artifacts": state.get("artifacts", {}),
        }

    except TimeoutError as e:
        logger.error("Planner LLM timeout: %s", e)
        error_plan = AgentPlan(
            tasks=[
                Task(
                    id="step_1",
                    description="直接回答用户问题（LLM 调用超时，使用备选方案）",
                    tool_name=None,
                    tool_args={},
                )
            ],
            original_requirement=user_input,
            summary="LLM 调用超时，尝试直接回答",
        )
        return {
            "plan": error_plan,
            "current_task_index": 0,
            "status": "executing",
            "input": user_input,
            "conversation_history": state.get("conversation_history", []),
            "artifacts": state.get("artifacts", {}),
        }

    except Exception as e:
        logger.exception("Planner failed: %s: %s", type(e).__name__, e)
        error_plan = AgentPlan(
            tasks=[
                Task(
                    id="step_1",
                    description="直接回答用户问题（规划失败，使用备选方案）",
                    tool_name=None,
                    tool_args={},
                )
            ],
            original_requirement=user_input,
            summary="规划失败，尝试直接回答",
        )
        return {
            "plan": error_plan,
            "current_task_index": 0,
            "status": "executing",
            "input": user_input,
            "conversation_history": state.get("conversation_history", []),
            "artifacts": state.get("artifacts", {}),
        }
