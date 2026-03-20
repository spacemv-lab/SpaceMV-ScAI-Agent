"""Per-user LLM runtime configuration storage."""

from __future__ import annotations

import logging
from typing import Optional

from app.config import settings
from app.memory.database import close_client, get_client

logger = logging.getLogger(__name__)


def escape_sql_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _default_runtime_config() -> dict:
    return {
        "provider": settings.default_llm_provider,
        "model": settings.default_llm_model,
        "temperature": 0.3,
        "max_tokens": 10000,
        "top_p": 0.9,
        "top_k": 40,
    }


class UserLLMConfigStore:
    """User-scoped runtime config with ClickHouse persistence and memory fallback."""

    def __init__(self) -> None:
        self._initialized = False
        self._cache: dict[str, dict] = {}

    async def _ensure_table(self) -> None:
        if self._initialized:
            return

        client = await get_client()
        if not client:
            return

        try:
            client.command(
                """
                CREATE TABLE IF NOT EXISTS user_llm_settings (
                    user_id String,
                    provider String,
                    model String,
                    temperature Float64,
                    max_tokens Int32,
                    top_p Float64,
                    top_k Int32,
                    updated_at DateTime DEFAULT now()
                ) ENGINE = ReplacingMergeTree(updated_at)
                ORDER BY user_id
                """
            )
            self._initialized = True
        except Exception:
            logger.exception("Create user_llm_settings table failed")
        finally:
            await close_client(client)

    async def get_user_config(self, user_id: str) -> dict:
        await self._ensure_table()

        client = await get_client()
        if client:
            try:
                escaped_user_id = escape_sql_string(user_id)
                result = client.query(
                    f"""
                    SELECT provider, model, temperature, max_tokens, top_p, top_k
                    FROM user_llm_settings
                    WHERE user_id = '{escaped_user_id}'
                    ORDER BY updated_at DESC
                    LIMIT 1
                    """
                )

                rows = list(result.named_results())
                if rows:
                    row = rows[0]
                    config = {
                        "provider": row.get("provider") or settings.default_llm_provider,
                        "model": row.get("model") or settings.default_llm_model,
                        "temperature": float(row.get("temperature", 0.3)),
                        "max_tokens": int(row.get("max_tokens", 10000)),
                        "top_p": float(row.get("top_p", 0.9)),
                        "top_k": int(row.get("top_k", 40)),
                    }
                    self._cache[user_id] = config
                    return config
            except Exception:
                logger.exception("Get user llm config failed: user_id=%s", user_id)
            finally:
                await close_client(client)

        cached = self._cache.get(user_id)
        if cached:
            return cached.copy()

        default_config = _default_runtime_config()
        self._cache[user_id] = default_config
        return default_config.copy()

    async def _save_config(self, user_id: str, config: dict) -> dict:
        await self._ensure_table()

        normalized = {
            "provider": str(config.get("provider") or settings.default_llm_provider),
            "model": str(config.get("model") or settings.default_llm_model),
            "temperature": float(config.get("temperature", 0.3)),
            "max_tokens": int(config.get("max_tokens", 10000)),
            "top_p": float(config.get("top_p", 0.9)),
            "top_k": int(config.get("top_k", 40)),
        }
        self._cache[user_id] = normalized

        client = await get_client()
        if client:
            try:
                escaped_user_id = escape_sql_string(user_id)
                escaped_provider = escape_sql_string(normalized["provider"])
                escaped_model = escape_sql_string(normalized["model"])

                client.command(
                    f"""
                    INSERT INTO user_llm_settings
                    (user_id, provider, model, temperature, max_tokens, top_p, top_k)
                    VALUES
                    (
                        '{escaped_user_id}',
                        '{escaped_provider}',
                        '{escaped_model}',
                        {normalized['temperature']},
                        {normalized['max_tokens']},
                        {normalized['top_p']},
                        {normalized['top_k']}
                    )
                    """
                )
            except Exception:
                logger.exception("Save user llm config failed: user_id=%s", user_id)
            finally:
                await close_client(client)

        return normalized.copy()

    async def set_user_model(self, user_id: str, provider: str, model: str) -> dict:
        config = await self.get_user_config(user_id)
        config["provider"] = provider
        config["model"] = model
        return await self._save_config(user_id, config)

    async def set_user_params(
        self,
        user_id: str,
        temperature: float,
        max_tokens: int,
        top_p: float,
        top_k: int,
    ) -> dict:
        config = await self.get_user_config(user_id)
        config["temperature"] = float(temperature)
        config["max_tokens"] = int(max_tokens)
        config["top_p"] = float(top_p)
        config["top_k"] = int(top_k)
        return await self._save_config(user_id, config)


user_llm_config_store = UserLLMConfigStore()

