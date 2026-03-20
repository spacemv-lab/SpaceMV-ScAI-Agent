from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime
from typing import Any

_IMAGE_RE = re.compile(r"!\[[^\]]*\]\((data:image/[^)]+)\)", re.IGNORECASE)
_MD_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_MD_SEP_CELL_RE = re.compile(r"^:?-{3,}:?$")
_PATH_TOKEN_RE = re.compile(r"([^.\[\]]+)|\[(\d+)\]")

_MISSING = object()


def _split_md_row(line: str) -> list[str]:
    if not _MD_ROW_RE.match(line or ""):
        return []
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_md_sep_row(line: str) -> bool:
    cells = _split_md_row(line)
    if not cells:
        return False
    return all(_MD_SEP_CELL_RE.match(cell) for cell in cells)


def extract_markdown_tables(text: str) -> list[dict[str, Any]]:
    """Extract markdown tables as structured rows."""
    lines = (text or "").splitlines()
    tables: list[dict[str, Any]] = []
    i = 0
    while i < len(lines) - 1:
        headers = _split_md_row(lines[i])
        if not headers or not _is_md_sep_row(lines[i + 1]):
            i += 1
            continue

        rows: list[dict[str, str]] = []
        j = i + 2
        while j < len(lines):
            cells = _split_md_row(lines[j])
            if not cells:
                break
            if len(cells) < len(headers):
                cells += [""] * (len(headers) - len(cells))
            if len(cells) > len(headers):
                cells = cells[: len(headers)]
            rows.append({headers[k]: cells[k] for k in range(len(headers))})
            j += 1

        tables.append(
            {
                "headers": headers,
                "rows": rows,
                "row_count": len(rows),
            }
        )
        i = j

    return tables


def extract_base64_images(text: str) -> list[str]:
    """Extract data:image links from markdown images."""
    return _IMAGE_RE.findall(text or "")


def extract_json_payload(text: str) -> Any | None:
    """Best-effort parse JSON from plain text or fenced json blocks."""
    content = (text or "").strip()
    if not content:
        return None

    try:
        return json.loads(content)
    except Exception:
        pass

    patterns = [
        r"```json\s*(\{[\s\S]*?\}|\[[\s\S]*?\])\s*```",
        r"```\s*(\{[\s\S]*?\}|\[[\s\S]*?\])\s*```",
    ]
    for pattern in patterns:
        match = re.search(pattern, content, re.IGNORECASE)
        if not match:
            continue
        try:
            return json.loads(match.group(1))
        except Exception:
            continue

    return None


def build_task_artifact(
    task_id: str,
    tool_name: str | None,
    raw_arguments: dict[str, Any] | None,
    resolved_arguments: dict[str, Any] | None,
    result_text: str,
    error: str | None,
    status: str,
) -> dict[str, Any]:
    """Build a normalized artifact from one task execution."""
    tables = extract_markdown_tables(result_text)
    images = extract_base64_images(result_text)
    json_payload = extract_json_payload(result_text)

    return {
        "task_id": task_id,
        "tool_name": tool_name,
        "status": status,
        "error": error,
        "raw_text": result_text,
        "json": json_payload,
        "tables": tables,
        "images": images,
        "arguments": deepcopy(raw_arguments) if isinstance(raw_arguments, dict) else raw_arguments,
        "resolved_arguments": (
            deepcopy(resolved_arguments) if isinstance(resolved_arguments, dict) else resolved_arguments
        ),
        "timestamp": datetime.now().isoformat(),
    }


def upsert_artifact(
    artifacts_store: dict[str, Any] | None,
    artifact: dict[str, Any],
) -> dict[str, Any]:
    """Insert or update task artifact while preserving historical order."""
    store = deepcopy(artifacts_store) if isinstance(artifacts_store, dict) else {}
    by_task = store.get("by_task")
    order = store.get("order")

    if not isinstance(by_task, dict):
        by_task = {}
    if not isinstance(order, list):
        order = []

    task_id = str(artifact.get("task_id", "")).strip()
    if not task_id:
        return store

    by_task[task_id] = artifact

    if task_id in order:
        order = [tid for tid in order if tid != task_id]
    order.append(task_id)

    store["by_task"] = by_task
    store["order"] = order
    store["latest_task_id"] = task_id
    return store


def _tokenize_path(path: str) -> list[str | int]:
    if not isinstance(path, str) or not path.strip():
        return []
    tokens: list[str | int] = []
    for match in _PATH_TOKEN_RE.finditer(path.strip()):
        key, idx = match.groups()
        if key is not None:
            if key.isdigit():
                tokens.append(int(key))
            else:
                tokens.append(key)
        elif idx is not None:
            tokens.append(int(idx))
    return tokens


def _get_by_path(artifacts_store: dict[str, Any], path: str) -> Any:
    tokens = _tokenize_path(path)
    if not tokens:
        return _MISSING

    by_task = artifacts_store.get("by_task", {}) if isinstance(artifacts_store, dict) else {}
    current: Any = artifacts_store

    first = tokens[0]
    if first == "last":
        latest = artifacts_store.get("latest_task_id")
        if not latest and isinstance(artifacts_store.get("order"), list) and artifacts_store["order"]:
            latest = artifacts_store["order"][-1]
        if not latest:
            return _MISSING
        current = by_task.get(latest, _MISSING)
        tokens = tokens[1:]
    elif isinstance(first, str) and first in by_task:
        current = by_task[first]
        tokens = tokens[1:]
    elif first == "tasks":
        current = by_task
        tokens = tokens[1:]

    if current is _MISSING:
        return _MISSING

    for token in tokens:
        if isinstance(token, int):
            if isinstance(current, list) and 0 <= token < len(current):
                current = current[token]
            else:
                return _MISSING
        else:
            if isinstance(current, dict) and token in current:
                current = current[token]
            else:
                return _MISSING

    return current


def _cast_scalar(value: Any, cast_type: str) -> Any:
    t = (cast_type or "").strip().lower()
    if not t:
        return value
    if t in {"str", "string"}:
        return "" if value is None else str(value)
    if t in {"int", "integer"}:
        return int(float(value))
    if t in {"float", "number"}:
        return float(value)
    if t in {"bool", "boolean"}:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value != 0
        s = str(value).strip().lower()
        if s in {"1", "true", "yes", "y", "on"}:
            return True
        if s in {"0", "false", "no", "n", "off", "", "none", "null"}:
            return False
        raise ValueError(f"无法转换为布尔值: {value!r}")
    raise ValueError(f"不支持的 cast 类型: {cast_type}")


def _apply_expression_transforms(value: Any, expr: dict[str, Any]) -> Any:
    out = value

    if "$map" in expr:
        key = expr["$map"]
        if isinstance(out, list):
            mapped = []
            for item in out:
                if not isinstance(item, dict):
                    raise ValueError("$map 仅支持 list[dict] 或 dict")
                mapped.append(item.get(key))
            out = mapped
        elif isinstance(out, dict):
            out = out.get(key)
        else:
            raise ValueError("$map 仅支持 list[dict] 或 dict")

    if "$index" in expr:
        idx = int(expr["$index"])
        if not isinstance(out, list):
            raise ValueError("$index 仅支持 list")
        if idx < 0 or idx >= len(out):
            raise ValueError(f"$index 越界: {idx}")
        out = out[idx]

    if "$slice" in expr:
        if not isinstance(out, list):
            raise ValueError("$slice 仅支持 list")
        slice_val = expr["$slice"]
        if isinstance(slice_val, int):
            out = out[:slice_val]
        elif isinstance(slice_val, list) and len(slice_val) == 2:
            start = None if slice_val[0] is None else int(slice_val[0])
            end = None if slice_val[1] is None else int(slice_val[1])
            out = out[start:end]
        else:
            raise ValueError("$slice 格式应为 int 或 [start, end]")

    if expr.get("$unique"):
        if not isinstance(out, list):
            raise ValueError("$unique 仅支持 list")
        dedup = []
        seen = set()
        for item in out:
            marker = json.dumps(item, ensure_ascii=False, sort_keys=True, default=str)
            if marker in seen:
                continue
            seen.add(marker)
            dedup.append(item)
        out = dedup

    if "$cast" in expr:
        cast_type = expr["$cast"]
        if isinstance(out, list):
            out = [_cast_scalar(item, cast_type) for item in out]
        else:
            out = _cast_scalar(out, cast_type)

    if "$join" in expr:
        if not isinstance(out, list):
            raise ValueError("$join 仅支持 list")
        sep = str(expr.get("$join", ","))
        out = sep.join("" if item is None else str(item) for item in out)

    return out


def _resolve_expression(expr: dict[str, Any], artifacts_store: dict[str, Any]) -> Any:
    ref_path = expr.get("$ref")
    from_path = expr.get("$from")
    path = ref_path if ref_path is not None else from_path

    if path is None:
        return expr

    value = _get_by_path(artifacts_store, str(path))
    if value is _MISSING:
        if "$default" in expr:
            value = _resolve_value(expr["$default"], artifacts_store)
        else:
            raise ValueError(f"引用路径不存在: {path}")

    return _apply_expression_transforms(value, expr)


def _resolve_value(value: Any, artifacts_store: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        if "$ref" in value or "$from" in value:
            return _resolve_expression(value, artifacts_store)
        return {k: _resolve_value(v, artifacts_store) for k, v in value.items()}

    if isinstance(value, list):
        return [_resolve_value(v, artifacts_store) for v in value]

    return value


def resolve_dynamic_args(args: Any, artifacts_store: dict[str, Any] | None) -> Any:
    """Resolve tool args with optional artifact references.

    This is opt-in: static args are returned unchanged.
    """
    store = artifacts_store if isinstance(artifacts_store, dict) else {}
    return _resolve_value(args, store)
