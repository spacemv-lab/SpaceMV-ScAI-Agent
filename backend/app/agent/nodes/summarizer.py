"""Summarizer node.

Generate the final user-facing response after task execution.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Callable, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.prompts.loader import render_prompt
from app.llm.factory import LLMFactory
from app.utils.reasoning import (
    clean_for_structured_parse,
    strip_reasoning_text,
)

logger = logging.getLogger(__name__)

_IMAGE_MD_RE = re.compile(r"!\[[^\]]*\]\(data:image/png;base64,[^)]+\)", re.IGNORECASE)
_THINK_END_RE = re.compile(r"</(?:think|analysis)>", re.IGNORECASE)


def filter_task_result(result: str) -> str:
    """Strip hidden reasoning from a task/model output."""
    if not result:
        return result
    return strip_reasoning_text(result)


class SummarizerStreamFilter:
    """Strict stream filter: only expose content after </think>."""

    def __init__(self) -> None:
        self._raw = ""
        self._sent_len = 0

    def _visible_after_end_marker(self) -> str:
        end_match = _THINK_END_RE.search(self._raw)
        if not end_match:
            return ""
        return self._raw[end_match.end() :]

    def feed(self, chunk: str) -> str:
        piece = str(chunk or "")
        if not piece:
            return ""

        self._raw += piece
        visible = self._visible_after_end_marker()
        if not visible:
            return ""
        visible = filter_task_result(visible).strip()
        if not visible:
            return ""

        if self._sent_len > len(visible):
            self._sent_len = 0
        if len(visible) <= self._sent_len:
            return ""

        delta = visible[self._sent_len :]
        self._sent_len = len(visible)
        return delta

    def final_text(self) -> str:
        visible = self._visible_after_end_marker()
        if visible:
            return filter_task_result(visible).strip()
        return filter_task_result(self._raw).strip()

    def flush(self) -> str:
        final_visible = self.final_text()
        if not final_visible:
            return ""

        if self._sent_len > len(final_visible):
            self._sent_len = 0
        if len(final_visible) <= self._sent_len:
            return ""

        delta = final_visible[self._sent_len :]
        self._sent_len = len(final_visible)
        return delta


def extract_json_from_response(response_text: str) -> dict:
    """Extract JSON object from model output."""
    cleaned_text = clean_for_structured_parse(response_text)

    try:
        data = json.loads(cleaned_text)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        pass

    patterns = [
        r"```json\s*(\{.*?\})\s*```",
        r"```\s*(\{.*?\})\s*```",
        r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}",
    ]

    for pattern in patterns:
        match = re.search(pattern, cleaned_text, re.DOTALL)
        if match:
            try:
                json_str = match.group(1) if match.lastindex and match.lastindex >= 1 else match.group(0)
                data = json.loads(json_str)
                return data if isinstance(data, dict) else {}
            except (json.JSONDecodeError, IndexError):
                continue

    return {}


def extract_chart_images(text: str) -> list[str]:
    """Extract base64 chart markdown images."""
    if not text:
        return []
    return _IMAGE_MD_RE.findall(text)


def is_single_draw_chart_task(plan: object) -> bool:
    """True when the plan contains exactly one draw chart task."""
    tasks = getattr(plan, "tasks", None)
    if not isinstance(tasks, list) or len(tasks) != 1:
        return False

    tool_name = str(getattr(tasks[0], "tool_name", "") or "").strip().lower()
    return tool_name in {"draw_chart", "chart"}


def build_single_draw_response(task_result: str) -> str:
    """Build a safe direct response for single draw-chart task."""
    filtered = filter_task_result(str(task_result or "")).strip()
    if not filtered:
        return "Chart generated."

    images = extract_chart_images(filtered)
    text_only = _IMAGE_MD_RE.sub("", filtered).strip()
    image_suffix = "\n\n".join(images).strip()

    if text_only and image_suffix:
        return f"{text_only}\n\n{image_suffix}"
    if image_suffix:
        return image_suffix
    return text_only


def truncate_result_text(text: str, max_lines: int = 40, max_chars: int = 1800) -> str:
    """Truncate overly long intermediate result text."""
    content = (text or "").strip()
    if not content:
        return ""

    lines = content.splitlines()
    truncated_by_lines = False
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        truncated_by_lines = True

    compact = "\n".join(lines).strip()
    truncated_by_chars = False
    if len(compact) > max_chars:
        compact = compact[:max_chars].rstrip()
        truncated_by_chars = True

    if truncated_by_lines or truncated_by_chars:
        compact += "\n...(truncated)"

    return compact


def sanitize_task_result(text: str) -> str:
    """Remove internal technical details from task outputs."""
    content = (text or "").strip()
    if not content:
        return ""

    # 1) Remove images; images are appended later in final response.
    content = _IMAGE_MD_RE.sub("", content)

    # 2) Remove SQL blocks.
    content = re.sub(r"原始 SQL:\s*```sql[\s\S]*?```", "", content, flags=re.IGNORECASE)
    content = re.sub(r"执行 SQL:\s*```sql[\s\S]*?```", "", content, flags=re.IGNORECASE)

    # 3) Remove generic code blocks.
    content = re.sub(r"```[\s\S]*?```", "", content)

    # 4) Remove common process prefixes.
    content = re.sub(r"^\s*结果:\s*", "", content, flags=re.IGNORECASE)
    content = re.sub(r"^\s*(提示|Note|说明)[:：]?\s*", "", content, flags=re.IGNORECASE)

    # 5) Normalize empty lines.
    content = re.sub(r"\n{3,}", "\n\n", content).strip()
    return content


async def generate_final_answer(
    llm,
    system_prompt: str,
    original_input: str,
    cleaned_results: list[dict[str, str]],
    on_stream_chunk: Optional[Callable] = None,
    stream: bool = True,
) -> str:
    """Generate final response from cleaned task results."""
    results_text = ""
    if cleaned_results:
        results_text = "\n\n".join(
            [
                f"Task: {r['description']}\nBusiness result: {r['result']}"
                for r in cleaned_results
            ]
        )

    context = f"""
## User request
{original_input}

## Task business results (technical details removed)

{results_text or "No execution result"}

Return concise user-facing conclusions and necessary data only.
Do not output SQL, tool parameters, execution state, step variables, or internal process details.
"""

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=context),
    ]

    if not stream:
        response = await llm.ainvoke(messages)
        return filter_task_result(str(response.content))

    full_response = ""
    stream_filter = SummarizerStreamFilter()
    async for chunk in llm.astream(messages):
        if hasattr(chunk, "content") and chunk.content:
            content_chunk = chunk.content
            full_response += content_chunk
            filtered_delta = stream_filter.feed(content_chunk)
            if filtered_delta and on_stream_chunk:
                await on_stream_chunk(filtered_delta)

    tail_delta = stream_filter.flush()
    if tail_delta and on_stream_chunk:
        await on_stream_chunk(tail_delta)

    # Keep raw response for downstream structured parsing (reasoning/answer fields).
    return full_response


async def summarizer_node(
    state: dict,
    on_status_change: Optional[Callable] = None,
    on_stream_chunk: Optional[Callable] = None,
) -> dict:
    """Summarizer node."""
    logger.info("Summarizer running")

    if on_status_change:
        logger.debug("Summarizer status callback: summarizing")
        await on_status_change("summarizing")

    results = []
    try:
        plan = state.get("plan")
        past_steps = state.get("past_steps", [])
        original_input = state.get("input", "")

        # Collect successful task outputs.
        if plan and getattr(plan, "tasks", None):
            for task in plan.tasks:
                if task.status == "success" and task.result:
                    filtered_result = filter_task_result(task.result)
                    results.append(
                        {
                            "description": task.description,
                            "result": filtered_result,
                        }
                    )

        # Single draw-chart task should bypass LLM summarization.
        if plan and is_single_draw_chart_task(plan):
            single_task = plan.tasks[0]
            if getattr(single_task, "status", "") == "success":
                final_response = build_single_draw_response(str(getattr(single_task, "result", "") or ""))
                if on_stream_chunk and final_response:
                    await on_stream_chunk(final_response)
                return {
                    "final_response": final_response,
                    "reasoning": "",
                    "status": "completed",
                    "input": state.get("input", ""),
                    "conversation_history": state.get("conversation_history", []),
                    "plan": state.get("plan"),
                    "tool_calls": state.get("tool_calls", []),
                    "artifacts": state.get("artifacts", {}),
                }

        if not results:
            # Fallback to past steps when no successful task outputs exist.
            results = [{"description": desc, "result": result} for desc, result in past_steps]

        # Clean results to avoid exposing technical details.
        cleaned_results = []
        for item in results:
            cleaned = sanitize_task_result(str(item.get("result", "")))
            if cleaned:
                cleaned_results.append(
                    {
                        "description": item.get("description", ""),
                        "result": truncate_result_text(cleaned, max_lines=40, max_chars=1800),
                    }
                )

        # Extract chart images (not sent into LLM prompt).
        chart_images = []
        for item in results:
            result_text = str(item.get("result", ""))
            images = extract_chart_images(result_text)
            if images:
                chart_images.extend(images)

        llm = LLMFactory.create()
        system_prompt = render_prompt("summarizer")

        should_stream = on_stream_chunk is not None
        response_text = await generate_final_answer(
            llm=llm,
            system_prompt=system_prompt,
            original_input=original_input,
            cleaned_results=cleaned_results,
            on_stream_chunk=on_stream_chunk if should_stream else None,
            stream=should_stream,
        )

        image_suffix = "\n\n".join(chart_images).strip()
        if image_suffix and should_stream and on_stream_chunk:
            await on_stream_chunk(("\n\n" + image_suffix) if response_text.strip() else image_suffix)

        json_data = extract_json_from_response(response_text)

        if json_data:
            reasoning = filter_task_result(str(json_data.get("reasoning", "")))
            answer = json_data.get("answer", response_text)
            final_answer = filter_task_result(str(answer)).strip()
            if image_suffix:
                final_answer = f"{final_answer}\n\n{image_suffix}" if final_answer else image_suffix

            return {
                "final_response": final_answer,
                "reasoning": reasoning,
                "status": "completed",
                "input": state.get("input", ""),
                "conversation_history": state.get("conversation_history", []),
                "plan": state.get("plan"),
                "tool_calls": state.get("tool_calls", []),
                "artifacts": state.get("artifacts", {}),
            }

        final_response = filter_task_result(response_text).strip()
        if image_suffix:
            final_response = f"{final_response}\n\n{image_suffix}" if final_response else image_suffix
        return {
            "final_response": final_response,
            "reasoning": "",
            "status": "completed",
            "input": state.get("input", ""),
            "conversation_history": state.get("conversation_history", []),
            "plan": state.get("plan"),
            "tool_calls": state.get("tool_calls", []),
            "artifacts": state.get("artifacts", {}),
        }

    except Exception as e:
        logger.exception("Summarizer failed: %s", e)

        simple_response = (
            "\n".join([f"- {r['description']}: {str(r['result'])[:200]}" for r in results[:5]])
            or "Task completed, but failed to generate detailed response."
        )
        simple_response = filter_task_result(simple_response).strip()

        return {
            "final_response": simple_response,
            "reasoning": "",
            "status": "completed",
            "input": state.get("input", ""),
            "conversation_history": state.get("conversation_history", []),
            "plan": state.get("plan"),
            "tool_calls": state.get("tool_calls", []),
            "artifacts": state.get("artifacts", {}),
        }
    finally:
        if on_status_change:
            await on_status_change("completed")
