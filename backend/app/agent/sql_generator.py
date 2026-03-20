from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.prompts.loader import render_prompt
from app.llm.factory import LLMFactory
from app.utils.reasoning import clean_for_structured_parse, extract_reasoning_text
_SQL_BLOCK_RE = re.compile(r"```sql\s*(.*?)\s*```", re.IGNORECASE | re.DOTALL)
_GENERIC_BLOCK_RE = re.compile(r"```\s*(.*?)\s*```", re.DOTALL)
_SQL_START_RE = re.compile(r"(?i)^\s*(with|select)\b")
_NARRATIVE_LINE_RE = re.compile(
    r"^\s*(不过|但是|需要|说明|解释|注[:：]|注意[:：]|however\b|note[:：])",
    re.IGNORECASE,
)
_SQL_CANDIDATE_RE = re.compile(
    r"(?is)\b(?:with|select)\b[\s\S]*?(?=(?:</think>|```|$|\n\s*(?:不过|但是|需要|说明|解释|注[:：]|注意[:：]|however\b|note[:：])))"
)


def _clean_sql_candidate(text: str) -> str:
    sql = (text or "").strip().strip("`")

    # Trim explicit trailing markers if any survived.
    for marker in ("</think>", "```"):
        if marker in sql:
            sql = sql.split(marker, 1)[0].strip()

    # Stop at the first obvious narrative line.
    kept_lines = []
    for line in sql.splitlines():
        if _NARRATIVE_LINE_RE.match(line):
            break
        kept_lines.append(line)

    sql = "\n".join(kept_lines).strip()

    # Keep only the first SQL statement.
    if ";" in sql:
        sql = sql.split(";", 1)[0].strip()

    return sql


def _is_sql_like(text: str) -> bool:
    return bool(_SQL_START_RE.match((text or "").strip()))


def _extract_sql(text: str) -> str:
    if not text:
        return ""

    cleaned = clean_for_structured_parse(text)

    # 1) Prefer sql fenced code blocks.
    sql_blocks = _SQL_BLOCK_RE.findall(cleaned)
    for block in reversed(sql_blocks):
        candidate = _clean_sql_candidate(block)
        if _is_sql_like(candidate):
            return candidate

    # 2) Fallback to generic fenced code blocks.
    generic_blocks = _GENERIC_BLOCK_RE.findall(cleaned)
    for block in reversed(generic_blocks):
        candidate = _clean_sql_candidate(block)
        if _is_sql_like(candidate):
            return candidate

    # 3) Extract SQL-like spans from plain text and use the last one.
    spans = [m.group(0) for m in _SQL_CANDIDATE_RE.finditer(cleaned)]
    for span in reversed(spans):
        candidate = _clean_sql_candidate(span)
        if _is_sql_like(candidate):
            return candidate

    # 4) Last-resort: use the last line that starts with SELECT/WITH.
    sql_lines = [line.strip() for line in cleaned.splitlines() if _is_sql_like(line)]
    if sql_lines:
        return _clean_sql_candidate(sql_lines[-1])

    return _clean_sql_candidate(cleaned)


def _to_history_text(conversation_history: list[dict], max_turns: int = 10) -> str:
    if not conversation_history:
        return ""
    tail = conversation_history[-max_turns:]
    lines = []
    for msg in tail:
        role = msg.get("role", "unknown")
        content = str(msg.get("content", "")).strip()
        if len(content) > 500:
            content = content[:500] + "..."
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


async def generate_satellites_sql(
    user_input: str,
    task_description: str,
    conversation_history: Optional[list[dict]] = None,
    include_reasoning: bool = False,
) -> str | tuple[str, str]:
    llm = LLMFactory.create(temperature=0)
    today = datetime.now().strftime("%Y-%m-%d")
    history_text = _to_history_text(conversation_history or [])
    system_prompt = render_prompt("sql_gen_satellites", today=today)
    if not system_prompt.strip():
        raise ValueError("sql_gen_satellites prompt 为空，无法生成 SQL")

    messages = [SystemMessage(content=system_prompt)]
    if history_text:
        messages.append(HumanMessage(content=f"对话历史:\n{history_text}"))

    messages.append(
        HumanMessage(
            content=(
                f"用户原始问题: {user_input}\n"
                f"当前执行任务: {task_description}\n"
                "请生成一条可执行 SQL。只输出 SQL，不要输出任何解释、推理或标签。"
            )
        )
    )

    response = await llm.ainvoke(messages)
    raw_response = str(response.content)
    sql = _extract_sql(raw_response)
    if not _is_sql_like(sql):
        preview = raw_response.strip().replace("\n", " ")
        if len(preview) > 220:
            preview = preview[:220] + "..."
        raise ValueError(f"SQL 生成失败，模型未返回有效 SQL: {preview}")
    if include_reasoning:
        return sql, extract_reasoning_text(raw_response)
    return sql
