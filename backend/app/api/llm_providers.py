"""
LLM 服务商配置 API

支持用户自定义 LLM 服务商配置
"""
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.llm.providers import llm_provider_store


router = APIRouter()


# ===== 请求/响应模型 =====

class LLMProviderCreate(BaseModel):
    """创建 LLM 服务商配置"""
    name: str = Field(..., description="服务商名称，如 OpenAI, DeepSeek")
    provider_type: str = Field(..., description="类型：openai, anthropic, ollama, custom")
    api_key: Optional[str] = Field(default=None, description="API Key")
    base_url: Optional[str] = Field(default=None, description="自定义 Base URL")
    models: list[dict] = Field(default_factory=list, description="可用模型列表")
    enabled: bool = Field(default=True, description="是否启用")


class LLMProviderUpdate(BaseModel):
    """更新 LLM 服务商配置"""
    name: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    models: Optional[list[dict]] = None
    enabled: Optional[bool] = None


class LLMProviderResponse(BaseModel):
    """LLM 服务商响应"""
    id: str
    name: str
    provider_type: str
    base_url: Optional[str]
    models: list[dict]
    enabled: bool
    # 注意：不返回 api_key


class ModelInfo(BaseModel):
    """模型信息"""
    id: str
    display_name: str
    context_window: int = 128000
    max_tokens: int = 4096


# ===== API 端点 =====

@router.get("/providers", response_model=list[LLMProviderResponse])
async def list_providers():
    """获取已配置的 LLM 服务商列表"""
    providers = await llm_provider_store.list_providers()
    return providers


@router.post("/providers", response_model=LLMProviderResponse)
async def create_provider(data: LLMProviderCreate):
    """添加新的 LLM 服务商配置"""
    provider_id = str(uuid4())
    provider = await llm_provider_store.create_provider(
        provider_id=provider_id,
        name=data.name,
        provider_type=data.provider_type,
        api_key=data.api_key,
        base_url=data.base_url,
        models=data.models,
        enabled=data.enabled,
    )
    return provider


@router.get("/providers/{provider_id}", response_model=LLMProviderResponse)
async def get_provider(provider_id: str):
    """获取指定服务商配置"""
    provider = await llm_provider_store.get_provider(provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="服务商不存在")
    return provider


@router.put("/providers/{provider_id}", response_model=LLMProviderResponse)
async def update_provider(provider_id: str, data: LLMProviderUpdate):
    """更新服务商配置"""
    provider = await llm_provider_store.update_provider(
        provider_id=provider_id,
        **data.model_dump(exclude_unset=True),
    )
    if not provider:
        raise HTTPException(status_code=404, detail="服务商不存在")
    return provider


@router.delete("/providers/{provider_id}")
async def delete_provider(provider_id: str):
    """删除服务商配置"""
    success = await llm_provider_store.delete_provider(provider_id)
    if not success:
        raise HTTPException(status_code=404, detail="服务商不存在")
    return {"status": "deleted", "provider_id": provider_id}


@router.post("/providers/{provider_id}/test")
async def test_provider_connection(provider_id: str):
    """测试服务商连接"""
    provider = await llm_provider_store.get_provider(provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="服务商不存在")
    
    # TODO: 实际测试连接
    success = await llm_provider_store.test_connection(provider_id)
    
    return {
        "status": "connected" if success else "failed",
        "provider_id": provider_id,
    }
