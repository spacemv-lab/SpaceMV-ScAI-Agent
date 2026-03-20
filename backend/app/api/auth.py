"""
认证 API

处理用户登录、登出等认证相关功能
"""
import logging
from typing import Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException

from app.memory.account import account_manager
from app.utils.auth_token import create_access_token


class LoginRequest(BaseModel):
    """登录请求模型"""
    name: str = Field(..., description="用户名", min_length=1, max_length=50)
    password: str = Field(..., description="密码", min_length=1)


class LoginResponse(BaseModel):
    """登录响应模型"""
    code: int = Field(..., description="状态码")
    result: str = Field(..., description="结果")
    msg: str = Field(..., description="消息")
    data: Optional[dict] = Field(None, description="用户数据")


router = APIRouter(prefix="/auth", tags=["认证"])
logger = logging.getLogger(__name__)


class ScaiSsoLoginRequest(BaseModel):
    """ScAI SSO request model."""
    user_id: Optional[str] = Field(None, description="ScAI user id")
    name: str = Field(..., description="ScAI user name", min_length=1, max_length=100)
    email: Optional[str] = Field(None, description="ScAI user email")
    auth_token: Optional[str] = Field(None, description="ScAI auth token")


def _is_active_status(status: object) -> bool:
    if status == 1:
        return True
    if isinstance(status, str):
        normalized = status.strip().lower()
        return normalized in {"1", "active"}
    return False


@router.post("/login", response_model=LoginResponse)
async def login(request: LoginRequest):
    """
    用户登录
    
    Args:
        request: 登录请求（用户名和密码）
    
    Returns:
        LoginResponse: 登录结果
    
    Raises:
        HTTPException: 登录失败时抛出异常
    """
    try:
        logger.info("Login attempt: name=%s", request.name)
        
        # 验证用户名和密码
        account = await account_manager.verify_password(request.name, request.password)
        
        if not account:
            # 用户名或密码错误
            logger.warning("Login failed: name=%s", request.name)
            raise HTTPException(
                status_code=401,
                detail="用户名或密码错误"
            )
        
        # 登录成功
        logger.info("Login success: name=%s", request.name, extra={"user_id": account["id"]})
        access_token = create_access_token(account["id"], account["name"])
        
        return LoginResponse(
            code=200,
            result="success",
            msg="登录成功",
            data={
                "id": account["id"],
                "name": account["name"],
                "email": account["email"],
                "status": account["status"],
                "token": access_token,
                "token_type": "Bearer",
            }
        )
    
    except HTTPException:
        # 重新抛出 HTTPException
        raise
    except RuntimeError as e:
        logger.error("Login failed: database unavailable, name=%s error=%s", request.name, e)
        raise HTTPException(
            status_code=503,
            detail="认证数据库不可用，请检查 ClickHouse 连接和 .env 配置",
        )
    except Exception as e:
        # 其他异常
        logger.exception("Login exception: name=%s", request.name)
        raise HTTPException(
            status_code=500,
            detail=f"登录失败: {str(e)}"
        )


@router.post("/scai-sso-login", response_model=LoginResponse)
async def scai_sso_login(request: ScaiSsoLoginRequest):
    """
    ScAI SSO login: trust upstream ScAI authenticated user and issue Agent token.
    """
    try:
        user_name = request.name.strip()
        if not user_name:
            raise HTTPException(status_code=400, detail="invalid_name")

        account = await account_manager.ensure_account_for_scai_sso(
            user_id=request.user_id,
            name=user_name,
            email=request.email,
        )

        if not account:
            raise HTTPException(status_code=401, detail="agent_user_not_found")

        if not _is_active_status(account.get("status")):
            raise HTTPException(status_code=403, detail="agent_user_status_invalid")

        user_id = account["id"]
        user_email = account.get("email") or ""
        access_token = create_access_token(user_id, account.get("name") or user_name)

        logger.info(
            "ScAI SSO login success: name=%s user_id=%s",
            user_name,
            user_id,
            extra={"user_id": user_id},
        )

        return LoginResponse(
            code=200,
            result="success",
            msg="登录成功",
            data={
                "id": user_id,
                "name": account.get("name") or user_name,
                "email": user_email,
                "status": account.get("status"),
                "token": access_token,
                "token_type": "Bearer",
            }
        )
    except HTTPException:
        raise
    except RuntimeError as e:
        logger.error("ScAI SSO login failed: database unavailable name=%s error=%s", request.name, e)
        raise HTTPException(status_code=503, detail="auth_db_unavailable")
    except Exception as e:
        logger.exception("ScAI SSO login exception: name=%s", request.name)
        raise HTTPException(status_code=500, detail=f"sso_login_failed: {str(e)}")


@router.get("/health")
async def health_check():
    """
    健康检查
    
    Returns:
        服务健康状态
    """
    return {
        "status": "ok",
        "service": "ScAI Agent Auth API",
        "version": "0.1.0"
    }
