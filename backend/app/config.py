"""
ScAI Agent Backend - 配置管理模块。

使用 pydantic-settings 从环境变量加载配置。
"""

import logging
import os
import sys
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)


def _resolve_env_file_path() -> Path:
    explicit_env = os.getenv("SCAI_AGENT_ENV_FILE")
    candidates: list[Path] = []

    if explicit_env:
        candidates.append(Path(explicit_env).expanduser())

    default_path = Path(__file__).resolve().parent.parent / ".env"
    candidates.append(default_path)
    candidates.append(Path.cwd() / ".env")

    for path in candidates:
        if path.exists():
            return path

    return default_path


ENV_FILE_PATH = _resolve_env_file_path()


class LLMProviderConfig(BaseSettings):
    """单个 LLM 服务商配置。"""

    api_key: str = ""
    base_url: str = ""
    enabled: bool = True


class Settings(BaseSettings):
    """全局配置。"""

    # ===== LLM 服务商配置 =====
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_base_url: str = Field(default="https://api.openai.com/v1", alias="OPENAI_BASE_URL")

    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    deepseek_base_url: str = Field(default="https://api.deepseek.com/v1", alias="DEEPSEEK_BASE_URL")

    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")

    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_keep_alive: str = Field(default="30m", alias="OLLAMA_KEEP_ALIVE")

    # 模型列表配置
    llm_models_ollama: str = Field(default="", alias="LLM_MODELS_OLLAMA")
    llm_models_deepseek: str = Field(default="", alias="LLM_MODELS_DEEPSEEK")
    llm_models_openai: str = Field(default="", alias="LLM_MODELS_OPENAI")
    llm_models_anthropic: str = Field(default="", alias="LLM_MODELS_ANTHROPIC")

    default_llm_provider: str = Field(default="deepseek", alias="DEFAULT_LLM_PROVIDER")
    default_llm_model: str = Field(default="deepseek-chat", alias="DEFAULT_LLM_MODEL")

    # ===== ClickHouse 配置 =====
    clickhouse_host: str = Field(default="localhost", alias="CLICKHOUSE_HOST")
    clickhouse_port: int = Field(default=9000, alias="CLICKHOUSE_PORT")
    clickhouse_user: str = Field(default="default", alias="CLICKHOUSE_USER")
    clickhouse_password: str = Field(default="", alias="CLICKHOUSE_PASSWORD")
    clickhouse_database: str = Field(default="scai_agent", alias="CLICKHOUSE_DATABASE")

    # ===== 服务配置 =====
    backend_host: str = Field(default="0.0.0.0", alias="BACKEND_HOST")
    backend_port: int = Field(default=8000, alias="BACKEND_PORT")

    # ===== 鉴权配置 =====
    auth_secret_key: str = Field(default="change-this-in-production", alias="AUTH_SECRET_KEY")
    auth_token_expire_hours: int = Field(default=24, alias="AUTH_TOKEN_EXPIRE_HOURS")

    # ===== MCP 配置 =====
    mcp_python_path: str = Field(default_factory=lambda: sys.executable, alias="MCP_PYTHON_PATH")

    # ===== 日志配置 =====
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_console_level: str = Field(default="WARNING", alias="LOG_CONSOLE_LEVEL")
    log_dir: str = Field(default="logs", alias="LOG_DIR")

    model_config = {
        "env_file": str(ENV_FILE_PATH),
        "env_file_encoding": "utf-8",
        "extra": "ignore",
        "env_prefix": "",
    }

    @field_validator("mcp_python_path", mode="before")
    @classmethod
    def normalize_mcp_python_path(cls, value: Optional[str]) -> str:
        """MCP Python 解释器未配置时自动使用当前后端解释器。"""
        if value is None:
            return sys.executable
        if isinstance(value, str):
            normalized = value.strip()
            if not normalized:
                return sys.executable
            return normalized
        return str(value)

    def get_llm_config(self, provider: Optional[str] = None) -> dict:
        """获取指定服务商的 LLM 配置。"""
        provider = provider or self.default_llm_provider

        configs = {
            "openai": {
                "api_key": self.openai_api_key,
                "base_url": self.openai_base_url,
                "models": self._parse_models(self.llm_models_openai),
            },
            "deepseek": {
                "api_key": self.deepseek_api_key,
                "base_url": self.deepseek_base_url,
                "models": self._parse_models(self.llm_models_deepseek),
            },
            "anthropic": {
                "api_key": self.anthropic_api_key,
                "models": self._parse_models(self.llm_models_anthropic),
            },
            "ollama": {
                "base_url": self.ollama_base_url,
                "models": self._parse_models(self.llm_models_ollama),
            },
        }

        return configs.get(provider, {})

    def _parse_models(self, models_str: str) -> list[dict]:
        """解析模型列表字符串。"""
        if not models_str:
            return []

        models = []
        for model in models_str.split(","):
            model = model.strip()
            if model:
                models.append({"id": model, "display_name": model})

        return models


# 全局配置单例
settings = Settings()

# 运行时配置（可动态修改）
runtime_config = {
    "default_llm_provider": settings.default_llm_provider,
    "default_llm_model": settings.default_llm_model,
}


def get_runtime_provider() -> str:
    """获取运行时的 LLM 服务商。"""
    return runtime_config.get("default_llm_provider", settings.default_llm_provider)


def get_runtime_model() -> str:
    """获取运行时的 LLM 模型。"""
    return runtime_config.get("default_llm_model", settings.default_llm_model)


def set_runtime_config(provider: str, model: str):
    """设置运行时的 LLM 配置。"""
    runtime_config["default_llm_provider"] = provider
    runtime_config["default_llm_model"] = model
    logger.info("Runtime config updated: provider=%s, model=%s", provider, model)


def log_settings_snapshot() -> None:
    """记录当前生效的非敏感配置，便于排查 .env 是否正确加载。"""
    logger.info(
        "Settings loaded: env_file=%s backend=%s:%s default_llm=%s/%s clickhouse=%s:%s/%s",
        ENV_FILE_PATH,
        settings.backend_host,
        settings.backend_port,
        settings.default_llm_provider,
        settings.default_llm_model,
        settings.clickhouse_host,
        settings.clickhouse_port,
        settings.clickhouse_database,
    )
