"""
会话管理 API

提供会话的 CRUD 操作
"""
from datetime import datetime
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel, Field

from app.memory.session import session_store
from app.utils.auth_token import verify_access_token


router = APIRouter()


def _verify_session_access(user_id: str, authorization: Optional[str]) -> dict:
    """校验用户访问权限"""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="未授权访问")

    token = authorization.split(" ", 1)[1].strip()
    payload = verify_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="令牌无效或已过期")

    if payload.get("sub") != user_id:
        raise HTTPException(status_code=403, detail="无权访问该用户会话")

    return payload


# ===== 请求/响应模型 =====

class SessionCreate(BaseModel):
    """创建会话请求"""
    title: Optional[str] = Field(default=None, description="会话标题，留空则自动生成")


class SessionUpdate(BaseModel):
    """更新会话请求"""
    title: Optional[str] = None


class SessionResponse(BaseModel):
    """会话响应"""
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0


class SessionDetailResponse(SessionResponse):
    """会话详情响应（含消息历史）"""
    messages: list[dict] = []


# ===== API 端点 =====

@router.get("", response_model=list[SessionResponse])
async def list_sessions(
    user_id: str,
    limit: int = 50,
    offset: int = 0,
    authorization: Optional[str] = Header(default=None),
):
    """获取会话列表"""
    _verify_session_access(user_id, authorization)
    sessions = await session_store.list_sessions(user_id=user_id, limit=limit, offset=offset)
    return sessions


@router.post("", response_model=SessionResponse)
async def create_session(
    user_id: str,
    data: SessionCreate,
    authorization: Optional[str] = Header(default=None),
):
    """创建新会话"""
    _verify_session_access(user_id, authorization)
    session_id = str(uuid4())
    title = data.title or f"新会话 {datetime.now().strftime('%m-%d %H:%M')}"
    
    session = await session_store.create_session(
        user_id=user_id,
        session_id=session_id,
        title=title,
    )
    return session


@router.get("/{session_id}", response_model=SessionDetailResponse)
async def get_session(
    user_id: str,
    session_id: str,
    authorization: Optional[str] = Header(default=None),
):
    """获取会话详情"""
    _verify_session_access(user_id, authorization)
    session = await session_store.get_session(user_id=user_id, session_id=session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


@router.put("/{session_id}", response_model=SessionResponse)
async def update_session(
    user_id: str,
    session_id: str,
    data: SessionUpdate,
    authorization: Optional[str] = Header(default=None),
):
    """更新会话"""
    _verify_session_access(user_id, authorization)
    session = await session_store.update_session(
        user_id=user_id,
        session_id=session_id,
        title=data.title,
    )
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


@router.delete("/{session_id}")
async def delete_session(
    user_id: str,
    session_id: str,
    authorization: Optional[str] = Header(default=None),
):
    """删除会话"""
    _verify_session_access(user_id, authorization)
    success = await session_store.delete_session(user_id=user_id, session_id=session_id)
    if not success:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"status": "deleted", "session_id": session_id}
