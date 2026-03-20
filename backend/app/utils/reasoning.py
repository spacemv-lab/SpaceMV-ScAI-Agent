from __future__ import annotations

import json
import re


_THINK_START_RE = re.compile(r"<(?:think|analysis)>", re.IGNORECASE)
_THINK_END_RE = re.compile(r"</(?:think|analysis)>", re.IGNORECASE)
_THINK_BLOCK_RE = re.compile(
    r"<(?:think|analysis)>[\s\S]*?</(?:think|analysis)>",
    re.IGNORECASE,
)
_LEADING_TO_END_RE = re.compile(r"(?is)^[\s\S]*?</(?:think|analysis)>")

# Keep patterns ASCII-safe to avoid source encoding variance.
_DIRECT_ANSWER_PREFIX_RE = re.compile(
    "^[\\s]*(?:"
    "\\u4f60\\u597d|\\u60a8\\u597d|\\u5f53\\u7136|\\u53ef\\u4ee5|\\u597d\\u7684|\\u6ca1\\u95ee\\u9898|"
    "\\u6839\\u636e|\\u4ee5\\u4e0b|\\u8fd9\\u91cc|\\u622a\\u81f3|\\u76ee\\u524d|"
    "hello|hi|sure|yes|no|based on|here)",
    re.IGNORECASE,
)
_ANSWER_CUE_RE = re.compile(
    "(?:"
    "\\u6700\\u7ec8\\u7b54\\u6848|\\u7b54\\u6848|\\u7ed3\\u8bba|\\u56de\\u590d|\\u8f93\\u51fa|"
    "final answer|answer)\\s*[:\\uff1a]\\s*",
    re.IGNORECASE,
)
_REASONING_LEAD_RE = re.compile(
    "^[\\s]*(?:"
    "\\u601d\\u8003|\\u63a8\\u7406|\\u5206\\u6790|\\u8ba9\\u6211|\\u5148\\u5206\\u6790|"
    "chain of thought|reasoning|analysis|let me think|i need to|first[,:\\s])",
    re.IGNORECASE,
)


def _strip_reasoning_markers(text: str) -> str:
    content = str(text or "")
    if not content:
        return ""
    content = _THINK_START_RE.sub("", content)
    content = _THINK_END_RE.sub("", content)
    return content.strip()


def _extract_balanced_json_objects(text: str) -> list[str]:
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
            if ch == '"':
                in_string = False
            continue

        if ch == '"':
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


def _extract_answer_from_jsonish(text: str) -> str:
    cleaned = clean_for_structured_parse(text)
    if not cleaned:
        return ""

    parsed_objects: list[dict] = []
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            parsed_objects.append(obj)
    except Exception:
        pass

    if not parsed_objects:
        for candidate in _extract_balanced_json_objects(cleaned):
            try:
                obj = json.loads(candidate)
            except Exception:
                continue
            if isinstance(obj, dict):
                parsed_objects.append(obj)

    for item in parsed_objects:
        answer = item.get("answer")
        if isinstance(answer, str) and answer.strip():
            return answer.strip()

    return ""


def _remove_reasoning_lead(text: str) -> str:
    content = text.strip()
    if not content:
        return content

    answer_match = _ANSWER_CUE_RE.search(content)
    if _REASONING_LEAD_RE.search(content) and answer_match:
        content = content[answer_match.end() :].strip()

    if _REASONING_LEAD_RE.search(content):
        parts = re.split(r"\n\s*\n", content, maxsplit=1)
        if len(parts) == 2 and parts[1].strip():
            return parts[1].strip()
        # Leading reasoning with no clear answer segment yet: hide during streaming.
        return ""

    return content


def strip_reasoning_text(text: str) -> str:
    """Return user-facing answer text without reasoning segments/tags."""
    content = str(text or "")
    if not content:
        return ""

    # Remove complete blocks first.
    content = _THINK_BLOCK_RE.sub("", content)

    # Handle models that only emit a closing marker: reasoning ... </think> answer
    end_match = _THINK_END_RE.search(content)
    if end_match:
        content = content[end_match.end() :]
    else:
        # If only an opening marker exists, treat the marker onward as reasoning.
        start_match = _THINK_START_RE.search(content)
        if start_match:
            content = content[: start_match.start()]

    # Remove any dangling markers.
    content = _THINK_START_RE.sub("", content)
    content = _THINK_END_RE.sub("", content)

    json_answer = _extract_answer_from_jsonish(content)
    if json_answer:
        content = json_answer

    content = _remove_reasoning_lead(content)
    return content.strip()


def extract_reasoning_text(text: str) -> str:
    """Return hidden reasoning text only (without marker tags)."""
    raw = str(text or "")
    if not raw:
        return ""

    reasoning_parts: list[str] = []

    # 1) Explicit <think>/<analysis> blocks.
    for match in _THINK_BLOCK_RE.finditer(raw):
        part = _strip_reasoning_markers(match.group(0))
        if part:
            reasoning_parts.append(part)

    # 2) Partial marker cases.
    if not reasoning_parts:
        end_match = _THINK_END_RE.search(raw)
        if end_match:
            prefix = raw[: end_match.start()]
            prefix = _strip_reasoning_markers(prefix)
            if prefix:
                reasoning_parts.append(prefix)
        else:
            start_match = _THINK_START_RE.search(raw)
            if start_match:
                suffix = raw[start_match.end() :]
                suffix = _strip_reasoning_markers(suffix)
                if suffix:
                    reasoning_parts.append(suffix)

    # 3) Models that output plain "reasoning lead + answer" without markers.
    if not reasoning_parts:
        cleaned = _THINK_BLOCK_RE.sub("", raw).strip()
        if cleaned and _REASONING_LEAD_RE.search(cleaned):
            answer_match = _ANSWER_CUE_RE.search(cleaned)
            if answer_match:
                lead = cleaned[: answer_match.start()]
            else:
                parts = re.split(r"\n\s*\n", cleaned, maxsplit=1)
                lead = parts[0] if parts else cleaned
            lead = _strip_reasoning_markers(lead)
            if lead:
                reasoning_parts.append(lead)

    # Deduplicate while preserving order.
    deduped: list[str] = []
    seen: set[str] = set()
    for item in reasoning_parts:
        normalized = item.strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(normalized)

    return "\n\n".join(deduped).strip()


def clean_for_structured_parse(text: str) -> str:
    """Clean reasoning wrappers before JSON/SQL extraction."""
    content = str(text or "")
    if not content:
        return ""

    content = _THINK_BLOCK_RE.sub("\n", content)
    content = _LEADING_TO_END_RE.sub("\n", content)
    # If there is an unmatched opening marker, drop the marker itself to reduce parse noise.
    start_match = _THINK_START_RE.search(content)
    if start_match and not _THINK_END_RE.search(content[start_match.end() :]):
        content = content[start_match.end() :]
    content = _THINK_START_RE.sub("\n", content)
    content = _THINK_END_RE.sub("\n", content)
    return content.strip()


class StreamReasoningFilter:
    """Incrementally filter reasoning content from streamed model output."""

    def __init__(
        self,
        plain_mode_buffer_chars: int = 120,
        suspect_reasoning_hold_chars: int = 2048,
        early_prefix_decision_chars: int = 24,
        strict_mode: bool = False,
    ) -> None:
        self._raw = ""
        self._sent_answer_len = 0
        self._plain_mode = False
        self._buffer_limit = max(0, int(plain_mode_buffer_chars))
        self._suspect_hold_limit = max(self._buffer_limit, int(suspect_reasoning_hold_chars))
        self._early_prefix_chars = max(0, int(early_prefix_decision_chars))
        self._strict_mode = bool(strict_mode)

    @staticmethod
    def _looks_like_direct_answer_prefix(text: str) -> bool:
        prefix = (text or "").lstrip()[:120]
        if not prefix:
            return False
        return bool(_DIRECT_ANSWER_PREFIX_RE.search(prefix))

    def _feed_strict(self) -> str:
        # Strict mode always derives deltas from fully stripped answer text.
        if _THINK_START_RE.search(self._raw) and not _THINK_END_RE.search(self._raw):
            return ""

        answer = strip_reasoning_text(self._raw)
        if not answer:
            return ""

        if self._sent_answer_len > len(answer):
            self._sent_answer_len = 0
        if len(answer) <= self._sent_answer_len:
            return ""

        delta = answer[self._sent_answer_len :]
        self._sent_answer_len = len(answer)
        return delta

    def feed(self, chunk: str) -> str:
        piece = str(chunk or "")
        if not piece:
            return ""

        self._raw += piece

        if self._strict_mode:
            return self._feed_strict()

        if self._plain_mode:
            unsent = self._raw[self._sent_answer_len :]
            if not unsent:
                return ""

            # If a reasoning start marker appears later, stop plain streaming
            # and switch back to marker-aware mode.
            late_start = _THINK_START_RE.search(unsent)
            if late_start:
                safe_prefix = unsent[: late_start.start()]
                if safe_prefix:
                    self._sent_answer_len += len(safe_prefix)
                self._plain_mode = False
                # Reset answer cursor for "after </think>" mode.
                self._sent_answer_len = 0
                return safe_prefix

            self._sent_answer_len = len(self._raw)
            return unsent

        # If closing marker exists, only emit content after it.
        end_match = _THINK_END_RE.search(self._raw)
        if end_match:
            answer = self._raw[end_match.end() :]
            if self._sent_answer_len > len(answer):
                # Marker mode switched from plain text to post-marker answer.
                self._sent_answer_len = 0
            if len(answer) <= self._sent_answer_len:
                return ""
            delta = answer[self._sent_answer_len :]
            self._sent_answer_len = len(answer)
            return delta

        # If opening marker exists but no close yet, keep buffering.
        if _THINK_START_RE.search(self._raw):
            return ""

        # If prefix already looks like a direct answer, enable plain mode early.
        if (
            len(self._raw) >= self._early_prefix_chars
            and self._looks_like_direct_answer_prefix(self._raw)
        ):
            self._plain_mode = True
            delta = self._raw[self._sent_answer_len :]
            self._sent_answer_len = len(self._raw)
            return delta

        # No markers seen yet: first keep a small buffer.
        if len(self._raw) < self._buffer_limit:
            return ""

        # Conservative fallback for closing-only reasoning outputs:
        # keep buffering for a longer window before allowing plain-mode streaming.
        if len(self._raw) < self._suspect_hold_limit:
            return ""

        # Consider this a normal answer stream without reasoning markers.
        self._plain_mode = True
        delta = self._raw[self._sent_answer_len :]
        self._sent_answer_len = len(self._raw)
        return delta

    def finalize(self) -> str:
        return strip_reasoning_text(self._raw)
