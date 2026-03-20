"""
MCP 服务配置 API

支持用户自定义 MCP 服务
"""
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.mcp_manager.manager import mcp_manager


router = APIRouter()


# ===== 请求/响应模型 =====

class MCPServiceCreate(BaseModel):
    """创建 MCP 服务配置"""
    name: str = Field(..., description="服务名称")
    transport: str = Field(default="stdio", description="传输类型：stdio, sse")
    command: str = Field(..., description="启动命令")
    args: list[str] = Field(default_factory=list, description="命令参数")
    env: Optional[dict[str, str]] = Field(default=None, description="环境变量")


class MCPServiceUpdate(BaseModel):
    """更新 MCP 服务配置"""
    name: Optional[str] = None
    command: Optional[str] = None
    args: Optional[list[str]] = None
    env: Optional[dict[str, str]] = None


class MCPServiceResponse(BaseModel):
    """MCP 服务响应"""
    id: str
    name: str
    transport: str
    command: str
    args: list[str]
    status: str  # connected, disconnected, error
    tools_count: int = 0


class MCPToolResponse(BaseModel):
    """MCP 工具响应"""
    name: str
    description: str
    parameters: dict


# ===== API 端点 =====

@router.get("/services", response_model=list[MCPServiceResponse])
async def list_services():
    """获取已配置的 MCP 服务列表"""
    services = await mcp_manager.list_services()
    return services


@router.post("/services", response_model=MCPServiceResponse)
async def create_service(data: MCPServiceCreate):
    """添加新的 MCP 服务"""
    service_id = str(uuid4())
    
    try:
        service = await mcp_manager.add_service(
            service_id=service_id,
            name=data.name,
            transport=data.transport,
            command=data.command,
            args=data.args,
            env=data.env,
        )
        return service
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"添加服务失败: {str(e)}")


@router.get("/services/{service_id}", response_model=MCPServiceResponse)
async def get_service(service_id: str):
    """获取指定 MCP 服务详情"""
    service = await mcp_manager.get_service(service_id)
    if not service:
        raise HTTPException(status_code=404, detail="服务不存在")
    return service


@router.delete("/services/{service_id}")
async def delete_service(service_id: str):
    """删除 MCP 服务"""
    success = await mcp_manager.remove_service(service_id)
    if not success:
        raise HTTPException(status_code=404, detail="服务不存在")
    return {"status": "deleted", "service_id": service_id}


@router.get("/services/{service_id}/tools", response_model=list[MCPToolResponse])
async def get_service_tools(service_id: str):
    """获取指定 MCP 服务的工具列表"""
    tools = await mcp_manager.get_service_tools(service_id)
    if tools is None:
        raise HTTPException(status_code=404, detail="服务不存在")
    return tools


@router.post("/services/{service_id}/reconnect")
async def reconnect_service(service_id: str):
    """重新连接 MCP 服务"""
    success = await mcp_manager.reconnect_service(service_id)
    if not success:
        raise HTTPException(status_code=400, detail="重连失败")
    return {"status": "connected", "service_id": service_id}


@router.get("/tools")
async def list_all_tools():
    """获取所有可用工具（跨所有 MCP 服务）"""
    tools = mcp_manager.get_all_tools()
    return {
        "total": len(tools),
        "tools": [
            {
                "name": name,
                "service": info.get("service"),
                "description": info.get("description", ""),
            }
            for name, info in tools.items()
        ],
    }
