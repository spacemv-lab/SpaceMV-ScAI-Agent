"""LLM factory."""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.language_models import BaseChatModel

from app.config import settings
from app.llm.runtime_context import get_llm_runtime_context

logger = logging.getLogger(__name__)


class LLMFactory:
    """Factory for creating LLM chat model instances."""

    @staticmethod
    def create(
        provider: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        user_id: Optional[str] = None,
        **kwargs,
    ) -> BaseChatModel:
        """Create an LLM instance using request runtime context first."""
        _ = user_id  # reserved for future use

        runtime_ctx = get_llm_runtime_context() or {}

        provider = provider or runtime_ctx.get("provider") or settings.default_llm_provider
        model = model or runtime_ctx.get("model") or settings.default_llm_model

        runtime_params = {
            "temperature": runtime_ctx.get("temperature", 0.3),
            "max_tokens": runtime_ctx.get("max_tokens", 10000),
            "top_p": runtime_ctx.get("top_p", 0.9),
            "top_k": runtime_ctx.get("top_k", 40),
        }

        if temperature is None:
            temperature = runtime_params["temperature"]

        max_tokens = kwargs.pop("max_tokens", runtime_params["max_tokens"])
        top_p = kwargs.pop("top_p", runtime_params["top_p"])
        top_k = kwargs.pop("top_k", runtime_params["top_k"])

        logger.debug(
            "Create LLM instance: provider=%s model=%s temperature=%s max_tokens=%s top_p=%s top_k=%s",
            provider,
            model,
            temperature,
            max_tokens,
            top_p,
            top_k,
        )

        if provider == "openai":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url if settings.openai_base_url else None,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
                timeout=120,
                **kwargs,
            )

        if provider == "deepseek":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                api_key=settings.deepseek_api_key,
                base_url=settings.deepseek_base_url,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
                timeout=120,
                **kwargs,
            )

        if provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                api_key=settings.anthropic_api_key,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                top_p=top_p,
                top_k=top_k,
                **kwargs,
            )

        if provider == "ollama":
            from langchain_ollama import ChatOllama

            return ChatOllama(
                base_url=settings.ollama_base_url,
                model=model,
                temperature=temperature,
                num_predict=max_tokens,
                top_p=top_p,
                top_k=top_k,
                keep_alive=settings.ollama_keep_alive,
                timeout=120,
                **kwargs,
            )

        raise ValueError(f"Unsupported LLM provider: {provider}")

    @staticmethod
    def create_from_config(provider_config: dict, model: Optional[str] = None) -> BaseChatModel:
        """Create an LLM instance from provider config record."""
        provider_type = provider_config.get("provider_type", "openai")
        api_key = provider_config.get("api_key", "")
        base_url = provider_config.get("base_url", "")

        if provider_type in ("openai", "deepseek", "custom"):
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                api_key=api_key,
                base_url=base_url if base_url else None,
                model=model or "gpt-4",
                temperature=0,
                timeout=120,
            )

        if provider_type == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                api_key=api_key,
                model=model or "claude-3-sonnet-20240229",
                temperature=0,
            )

        if provider_type == "ollama":
            from langchain_ollama import ChatOllama

            return ChatOllama(
                base_url=base_url or "http://localhost:11434",
                model=model or "llama3",
                temperature=0,
            )

        raise ValueError(f"Unsupported provider type: {provider_type}")
