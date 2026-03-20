from __future__ import annotations

import re
from typing import Any

import clickhouse_connect
from fastmcp import FastMCP

from app.config import settings


mcp = FastMCP("satellites_query")

DEFAULT_RETURN_LIMIT = 500
OVERFLOW_CHECK_LIMIT = DEFAULT_RETURN_LIMIT + 1

_DANGEROUS_SQL_RE = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|create|grant|revoke|attach|optimize)\b",
    re.IGNORECASE,
)
_ALLOWED_TABLE_RE = re.compile(r"\b(satellites|constellations|sensor_paras)\b", re.IGNORECASE)
_NON_SQL_MARKER_RE = re.compile(r"</?think>|</?analysis>|```", re.IGNORECASE)


def _normalize_sql(sql: str) -> str:
    sql_clean = (sql or "").strip()
    if sql_clean.endswith(";"):
        sql_clean = sql_clean[:-1].strip()
    return sql_clean


def _validate_sql(sql: str) -> None:
    if not sql:
        raise ValueError("SQL 不能为空")

    if _NON_SQL_MARKER_RE.search(sql):
        raise ValueError("SQL 包含非 SQL 文本（如思维链/代码块标记）")

    if ";" in sql:
        raise ValueError("只允许单条 SELECT/WITH 查询")

    lower = sql.lower()
    if not (lower.startswith("select") or lower.startswith("with")):
        raise ValueError("只允许 SELECT/WITH 只读查询")

    if _DANGEROUS_SQL_RE.search(sql):
        raise ValueError("检测到危险 SQL 关键字，仅允许只读查询")

    if not _ALLOWED_TABLE_RE.search(sql):
        raise ValueError("查询必须包含 satellites/constellations/sensor_paras 表")


def _wrap_with_limit(sql: str, limit: int = OVERFLOW_CHECK_LIMIT) -> str:
    # Outer LIMIT enforces bounded output and helps detect overflow.
    return f"SELECT * FROM ({sql}) AS _scai_sat_query LIMIT {limit}"


def _format_markdown_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "查询成功，但未返回数据。"

    columns = list(rows[0].keys())
    header = "| " + " | ".join(columns) + " |"
    sep = "| " + " | ".join(["---"] * len(columns)) + " |"

    body = []
    for row in rows:
        values = []
        for col in columns:
            val = row.get(col, "")
            text = str(val)
            text = text.replace("\n", " ").replace("\r", " ").replace("|", "\\|")
            values.append(text)
        body.append("| " + " | ".join(values) + " |")

    return "\n".join([header, sep] + body)


def _query(sql: str) -> list[dict[str, Any]]:
    client = clickhouse_connect.get_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        username=settings.clickhouse_user,
        password=settings.clickhouse_password,
        database=settings.clickhouse_database,
    )
    try:
        result = client.query(sql)
        return list(result.named_results())
    finally:
        try:
            client.close()
        except Exception:
            pass


@mcp.tool()
def query_satellites(sql: str) -> str:
    """
    执行只读 SQL 查询并返回结果。

    Args:
        sql: 单条 SELECT/WITH 查询语句。

    Returns:
        Markdown 文本，包含原始 SQL、执行 SQL 和查询结果表格。

    约束:
    - 仅允许单条 SELECT/WITH
    - 禁止 DDL/DML
    - 仅允许 satellites/constellations/sensor_paras 相关查询
    - 最大返回 500 行，超过时提示只返回部分结果
    """
    try:
        sql_clean = _normalize_sql(sql)
        _validate_sql(sql_clean)

        sql_executed = _wrap_with_limit(sql_clean)
        rows = _query(sql_executed)

        is_truncated = len(rows) > DEFAULT_RETURN_LIMIT
        if is_truncated:
            rows = rows[:DEFAULT_RETURN_LIMIT]

        table_md = _format_markdown_table(rows)

        overflow_notice = ""
        if is_truncated:
            overflow_notice = (
                f"\n\n提示: 查询结果超过 {DEFAULT_RETURN_LIMIT} 行，"
                f"当前仅返回前 {DEFAULT_RETURN_LIMIT} 行。建议增加筛选条件后重试。"
            )

        return (
            f"原始 SQL:\n```sql\n{sql_clean}\n```\n\n"
            f"执行 SQL:\n```sql\n{sql_executed}\n```\n\n"
            f"结果:\n{table_md}{overflow_notice}"
        )
    except Exception as e:
        return f"查询失败: {e}"


if __name__ == "__main__":
    mcp.run()
