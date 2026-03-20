"""
Reflector node.

Analyze failed tasks and decide whether to retry or replan.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.prompts.loader import render_prompt
from app.llm.factory import LLMFactory
from app.utils.reasoning import clean_for_structured_parse, strip_reasoning_text

logger = logging.getLogger(__name__)


async def reflector_node(
    state: dict,
    on_status_change: Optional[Callable] = None,
) -> dict:
    logger.info("Reflector running")

    if on_status_change:
        await on_status_change("reflecting")

    plan = state.get("plan")
    if not plan:
        logger.debug("Reflector skipped: no plan")
        return {"status": "summarizing"}

    failed_tasks = [t for t in plan.tasks if t.status == "failed"]
    if not failed_tasks:
        return {"status": "executing"}

    failed_task = failed_tasks[0]
    past_steps = state.get("past_steps", [])
    steps_text = "\n".join(
        [
            f"- {desc}: {result[:200]}..." if len(str(result)) > 200 else f"- {desc}: {result}"
            for desc, result in past_steps[-5:]
        ]
    )

    context = f"""
## 失败任务
- 描述: {failed_task.description}
- 工具: {failed_task.tool_name}
- 参数: {failed_task.tool_args}
- 错误: {failed_task.error or failed_task.result}

## 执行历史
{steps_text}

## 原始需求
{state.get('input', '')}
"""

    llm = LLMFactory.create()
    system_prompt = render_prompt("reflector")
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=context),
    ]

    try:
        response = await llm.ainvoke(messages)
        raw_analysis = str(response.content)
        analysis = clean_for_structured_parse(raw_analysis) or strip_reasoning_text(raw_analysis)
        should_replan = (
            '"should_replan": true' in analysis.lower()
            or "需要重新规划" in analysis
            or "replan" in analysis.lower()
        )

        if should_replan:
            return {
                "status": "planning",
                "step_count": state.get("step_count", 0) + 1,
                "plan": plan,
                "input": state.get("input", ""),
                "conversation_history": state.get("conversation_history", []),
                "artifacts": state.get("artifacts", {}),
            }

        # Simple retry path.
        failed_task.status = "pending"
        failed_task.error = None
        return {
            "plan": plan,
            "status": "executing",
            "step_count": state.get("step_count", 0) + 1,
            "input": state.get("input", ""),
            "conversation_history": state.get("conversation_history", []),
            "artifacts": state.get("artifacts", {}),
        }

    except Exception as e:
        logger.exception("Reflector failed: %s", e)
        return {
            "status": "planning",
            "step_count": state.get("step_count", 0) + 1,
            "plan": plan,
            "input": state.get("input", ""),
            "conversation_history": state.get("conversation_history", []),
            "available_tools": state.get("available_tools", []),
            "past_steps": state.get("past_steps", []),
            "tool_calls": state.get("tool_calls", []),
            "artifacts": state.get("artifacts", {}),
        }
