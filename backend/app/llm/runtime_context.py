"""Request-scoped LLM runtime context."""

from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Optional, TypedDict


class LLMRuntimeContext(TypedDict):
    provider: str
    model: str
    temperature: float
    max_tokens: int
    top_p: float
    top_k: int


_CURRENT_RUNTIME: ContextVar[Optional[LLMRuntimeContext]] = ContextVar(
    "scai_agent_current_llm_runtime",
    default=None,
)


def set_llm_runtime_context(config: LLMRuntimeContext) -> Token:
    return _CURRENT_RUNTIME.set(config)


def reset_llm_runtime_context(token: Token) -> None:
    _CURRENT_RUNTIME.reset(token)


def get_llm_runtime_context() -> Optional[LLMRuntimeContext]:
    return _CURRENT_RUNTIME.get()

