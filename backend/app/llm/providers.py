"""
LLM 服务商配置存储

使用 ClickHouse 存储用户自定义的 LLM 服务商配置
"""
import ast
import json
import logging
from typing import Optional

from app.config import settings
from app.memory.database import close_client, get_client

logger = logging.getLogger(__name__)


def escape_sql_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def parse_models(models_raw: str) -> list[dict]:
    if not models_raw:
        return []

    try:
        parsed = json.loads(models_raw)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        pass

    # 兼容历史数据格式（Python 列表字符串）
    try:
        parsed = ast.literal_eval(models_raw)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


class LLMProviderStore:
    """LLM 服务商配置存储"""

    def __init__(self):
        self._initialized = False

    async def _ensure_table(self):
        """确保表存在"""
        if self._initialized:
            return

        client = await get_client()
        if client:
            try:
                client.command(
                    """
                    CREATE TABLE IF NOT EXISTS llm_providers (
                        id String,
                        name String,
                        provider_type String,
                        api_key String,
                        base_url String,
                        models String,
                        enabled UInt8,
                        created_at DateTime DEFAULT now(),
                        updated_at DateTime DEFAULT now()
                    ) ENGINE = MergeTree()
                    ORDER BY id
                    """
                )
                self._initialized = True
            except Exception as e:
                logger.exception("Create llm_providers table failed")
            finally:
                await close_client(client)

    async def list_providers(self) -> list[dict]:
        """获取所有服务商配置"""
        await self._ensure_table()

        client = await get_client()
        if not client:
            return self._get_default_providers()

        try:
            result = client.query(
                "SELECT id, name, provider_type, base_url, models, enabled FROM llm_providers"
            )

            providers = []
            for row in result.named_results():
                providers.append(
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "provider_type": row["provider_type"],
                        "base_url": row["base_url"],
                        "models": parse_models(row["models"]),
                        "enabled": bool(row["enabled"]),
                    }
                )

            if not providers:
                return self._get_default_providers()

            return providers
        except Exception as e:
            logger.exception("List providers failed")
            return self._get_default_providers()
        finally:
            await close_client(client)

    def _get_default_providers(self) -> list[dict]:
        """返回默认服务商配置（从环境变量读取）"""
        providers = []

        deepseek_config = settings.get_llm_config("deepseek")
        if deepseek_config.get("models"):
            providers.append(
                {
                    "id": "default-deepseek",
                    "name": "DeepSeek",
                    "provider_type": "deepseek",
                    "base_url": deepseek_config.get("base_url"),
                    "models": deepseek_config.get("models", []),
                    "enabled": True,
                }
            )

        openai_config = settings.get_llm_config("openai")
        if openai_config.get("models"):
            providers.append(
                {
                    "id": "default-openai",
                    "name": "OpenAI",
                    "provider_type": "openai",
                    "base_url": openai_config.get("base_url"),
                    "models": openai_config.get("models", []),
                    "enabled": True,
                }
            )

        ollama_config = settings.get_llm_config("ollama")
        if ollama_config.get("models"):
            providers.append(
                {
                    "id": "default-ollama",
                    "name": "Ollama",
                    "provider_type": "ollama",
                    "base_url": ollama_config.get("base_url"),
                    "models": ollama_config.get("models", []),
                    "enabled": True,
                }
            )

        anthropic_config = settings.get_llm_config("anthropic")
        if anthropic_config.get("models"):
            providers.append(
                {
                    "id": "default-anthropic",
                    "name": "Anthropic",
                    "provider_type": "anthropic",
                    "base_url": "",
                    "models": anthropic_config.get("models", []),
                    "enabled": True,
                }
            )

        return providers

    async def create_provider(
        self,
        provider_id: str,
        name: str,
        provider_type: str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        models: Optional[list[dict]] = None,
        enabled: bool = True,
    ) -> dict:
        """创建服务商配置"""
        await self._ensure_table()

        client = await get_client()
        if client:
            try:
                client.command(
                    """
                    INSERT INTO llm_providers (id, name, provider_type, api_key, base_url, models, enabled)
                    VALUES
                    """,
                    [
                        (
                            provider_id,
                            name,
                            provider_type,
                            api_key or "",
                            base_url or "",
                            json.dumps(models or [], ensure_ascii=False),
                            int(enabled),
                        )
                    ],
                )
            except Exception as e:
                logger.exception("Create provider failed: provider_id=%s", provider_id)
            finally:
                await close_client(client)

        return {
            "id": provider_id,
            "name": name,
            "provider_type": provider_type,
            "base_url": base_url,
            "models": models or [],
            "enabled": enabled,
        }

    async def get_provider(self, provider_id: str) -> Optional[dict]:
        """获取指定服务商"""
        providers = await self.list_providers()
        for provider in providers:
            if provider["id"] == provider_id:
                return provider
        return None

    async def update_provider(self, provider_id: str, **kwargs) -> Optional[dict]:
        """更新服务商配置并持久化到数据库"""
        await self._ensure_table()

        provider = await self.get_provider(provider_id)
        if not provider:
            return None

        updates = kwargs.copy()
        merged = provider.copy()
        merged.update({k: v for k, v in updates.items() if k != "api_key"})

        client = await get_client()
        if client:
            try:
                escaped_id = escape_sql_string(provider_id)
                set_expr = []

                if "name" in updates:
                    set_expr.append(f"name = '{escape_sql_string(str(updates['name']))}'")
                if "provider_type" in updates:
                    set_expr.append(
                        f"provider_type = '{escape_sql_string(str(updates['provider_type']))}'"
                    )
                if "api_key" in updates:
                    set_expr.append(f"api_key = '{escape_sql_string(str(updates['api_key']))}'")
                if "base_url" in updates:
                    set_expr.append(f"base_url = '{escape_sql_string(str(updates['base_url']))}'")
                if "models" in updates:
                    set_expr.append(
                        f"models = '{escape_sql_string(json.dumps(updates['models'], ensure_ascii=False))}'"
                    )
                if "enabled" in updates:
                    set_expr.append(f"enabled = {1 if updates['enabled'] else 0}")

                if set_expr:
                    set_expr.append("updated_at = now()")
                    client.command(
                        f"ALTER TABLE llm_providers UPDATE {', '.join(set_expr)} "
                        f"WHERE id = '{escaped_id}'"
                    )
            except Exception as e:
                logger.exception("Update provider failed: provider_id=%s", provider_id)
            finally:
                await close_client(client)

        return merged

    async def delete_provider(self, provider_id: str) -> bool:
        """删除服务商配置"""
        client = await get_client()
        if client:
            try:
                client.command(
                    "ALTER TABLE llm_providers DELETE WHERE id = %(id)s",
                    {"id": provider_id},
                )
                return True
            except Exception as e:
                logger.exception("Delete provider failed: provider_id=%s", provider_id)
            finally:
                await close_client(client)
        return False

    async def test_connection(self, provider_id: str) -> bool:
        """测试服务商连接"""
        provider = await self.get_provider(provider_id)
        if not provider:
            return False

        try:
            from app.llm.factory import LLMFactory

            llm = LLMFactory.create_from_config(provider)
            await llm.ainvoke("Hello")
            return True
        except Exception:
            return False


# 全局单例
llm_provider_store = LLMProviderStore()
