"""LLM configuration API (user-isolated)."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.memory.user_llm_config import user_llm_config_store
from app.utils.auth_token import verify_access_token

router = APIRouter()
logger = logging.getLogger(__name__)


class LLMParams(BaseModel):
    temperature: float = 0.3
    max_tokens: int = 10000
    top_p: float = 0.9
    top_k: int = 40


def _get_current_user_id(authorization: Optional[str]) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="unauthorized")

    token = authorization.split(" ", 1)[1].strip()
    payload = verify_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="token_invalid_or_expired")

    user_id = str(payload.get("sub") or "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="token_subject_missing")

    return user_id


@router.post("/config")
async def set_llm_config(config: dict, authorization: Optional[str] = Header(default=None)):
    user_id = _get_current_user_id(authorization)

    provider = str(config.get("provider") or "").strip()
    model = str(config.get("model") or "").strip()

    if not provider or not model:
        return {"success": False, "error": "invalid_config"}

    saved = await user_llm_config_store.set_user_model(user_id, provider, model)
    logger.info(
        "User LLM config updated: user_id=%s provider=%s model=%s",
        user_id,
        provider,
        model,
        extra={"user_id": user_id},
    )

    return {
        "success": True,
        "provider": saved["provider"],
        "model": saved["model"],
    }


@router.get("/config")
async def get_llm_config(authorization: Optional[str] = Header(default=None)):
    user_id = _get_current_user_id(authorization)
    saved = await user_llm_config_store.get_user_config(user_id)

    return {
        "provider": saved["provider"],
        "model": saved["model"],
    }


@router.post("/params")
async def set_llm_params(params: LLMParams, authorization: Optional[str] = Header(default=None)):
    user_id = _get_current_user_id(authorization)

    saved = await user_llm_config_store.set_user_params(
        user_id=user_id,
        temperature=params.temperature,
        max_tokens=params.max_tokens,
        top_p=params.top_p,
        top_k=params.top_k,
    )

    logger.info(
        "User LLM params updated: user_id=%s temperature=%s max_tokens=%s top_p=%s top_k=%s",
        user_id,
        saved["temperature"],
        saved["max_tokens"],
        saved["top_p"],
        saved["top_k"],
        extra={"user_id": user_id},
    )

    return {
        "success": True,
        "params": {
            "temperature": saved["temperature"],
            "max_tokens": saved["max_tokens"],
            "top_p": saved["top_p"],
            "top_k": saved["top_k"],
        },
    }


@router.get("/params")
async def get_llm_params(authorization: Optional[str] = Header(default=None)):
    user_id = _get_current_user_id(authorization)
    saved = await user_llm_config_store.get_user_config(user_id)

    return {
        "params": {
            "temperature": saved["temperature"],
            "max_tokens": saved["max_tokens"],
            "top_p": saved["top_p"],
            "top_k": saved["top_k"],
        }
    }


@router.get("/models")
async def get_llm_models(authorization: Optional[str] = Header(default=None)):
    user_id = _get_current_user_id(authorization)
    current = await user_llm_config_store.get_user_config(user_id)

    providers = []

    deepseek_config = settings.get_llm_config("deepseek")
    if deepseek_config.get("models"):
        providers.append(
            {
                "id": "deepseek",
                "name": "DeepSeek",
                "icon": "D",
                "models": deepseek_config.get("models", []),
            }
        )

    openai_config = settings.get_llm_config("openai")
    if openai_config.get("models"):
        providers.append(
            {
                "id": "openai",
                "name": "OpenAI",
                "icon": "O",
                "models": openai_config.get("models", []),
            }
        )

    ollama_config = settings.get_llm_config("ollama")
    if ollama_config.get("models"):
        providers.append(
            {
                "id": "ollama",
                "name": "Ollama",
                "icon": "L",
                "models": ollama_config.get("models", []),
            }
        )

    anthropic_config = settings.get_llm_config("anthropic")
    if anthropic_config.get("models"):
        providers.append(
            {
                "id": "anthropic",
                "name": "Anthropic",
                "icon": "A",
                "models": anthropic_config.get("models", []),
            }
        )

    current_provider = current["provider"]
    current_model = current["model"]

    if current_provider and current_model:
        target_provider = next(
            (provider for provider in providers if provider.get("id") == current_provider),
            None,
        )

        if target_provider is None:
            providers.append(
                {
                    "id": current_provider,
                    "name": current_provider.capitalize(),
                    "icon": "*",
                    "models": [{"id": current_model, "display_name": current_model}],
                }
            )
        elif not any(model.get("id") == current_model for model in target_provider.get("models", [])):
            target_provider.setdefault("models", []).insert(
                0,
                {"id": current_model, "display_name": current_model},
            )

    return {
        "providers": providers,
        "current": {
            "provider": current_provider,
            "model": current_model,
        },
    }
