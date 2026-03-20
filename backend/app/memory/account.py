"""
用户账户管理

处理用户登录、认证等功能
"""
import base64
import logging
import secrets
import uuid
from typing import Optional
from datetime import datetime

from app.memory.database import get_client, close_client
from app.utils.password import compare_password, hash_password

logger = logging.getLogger(__name__)


def escape_sql_string(s: str) -> str:
    """转义 SQL 字符串中的特殊字符"""
    return s.replace("\\", "\\\\").replace("'", "\\'")


class AccountManager:
    """用户账户管理器"""
    
    async def get_account_by_name(self, name: str) -> Optional[dict]:
        """
        根据用户名获取账户信息
        
        Args:
            name: 用户名
        
        Returns:
            账户信息字典，如果不存在返回 None
        """
        client = await get_client()
        if not client:
            raise RuntimeError("clickhouse_unavailable")
        
        try:
            escaped_name = escape_sql_string(name)
            result = client.query(
                f"SELECT id, name, email, status, create_at, updated_at, password, password_salt FROM account WHERE name = '{escaped_name}'"
            )
            
            rows = list(result.named_results())
            if not rows:
                return None
            
            row = rows[0]
            return {
                "id": row["id"],
                "name": row["name"],
                "email": row["email"],
                "status": row["status"],
                "password": row["password"],
                "password_salt": row["password_salt"],
                "created_at": row["create_at"].isoformat() if hasattr(row["create_at"], 'isoformat') else str(row["create_at"]),
                "updated_at": row["updated_at"].isoformat() if hasattr(row["updated_at"], 'isoformat') else str(row["updated_at"]),
            }
        except RuntimeError:
            raise
        except Exception as e:
            logger.exception("Query account by name failed: name=%s", name)
            return None
        finally:
            await close_client(client)
    
    async def get_account_by_id(self, account_id: str) -> Optional[dict]:
        """
        根据账户 ID 获取账户信息
        
        Args:
            account_id: 账户 ID
        
        Returns:
            账户信息字典，如果不存在返回 None
        """
        client = await get_client()
        if not client:
            raise RuntimeError("clickhouse_unavailable")
        
        try:
            escaped_id = escape_sql_string(account_id)
            result = client.query(
                f"SELECT id, name, email, status, create_at, updated_at, password, password_salt FROM account WHERE id = '{escaped_id}'"
            )
            
            rows = list(result.named_results())
            if not rows:
                return None
            
            row = rows[0]
            return {
                "id": row["id"],
                "name": row["name"],
                "email": row["email"],
                "status": row["status"],
                "password": row["password"],
                "password_salt": row["password_salt"],
                "created_at": row["create_at"].isoformat() if hasattr(row["create_at"], 'isoformat') else str(row["create_at"]),
                "updated_at": row["updated_at"].isoformat() if hasattr(row["updated_at"], 'isoformat') else str(row["updated_at"]),
            }
        except RuntimeError:
            raise
        except Exception as e:
            logger.exception("Query account by id failed: account_id=%s", account_id)
            return None
        finally:
            await close_client(client)
    
    async def verify_password(self, name: str, password: str) -> Optional[dict]:
        """
        验证用户密码
        
        Args:
            name: 用户名
            password: 密码
        
        Returns:
            账户信息字典，验证失败返回 None
        """
        account = await self.get_account_by_name(name)
        if not account:
            logger.warning("Verify password failed: user not found name=%s", name)
            return None
        
        try:
            password_hashed = account.get("password")
            password_salt = account.get("password_salt")
            
            if not password_hashed or not password_salt:
                logger.warning("Verify password failed: incomplete account data name=%s", name)
                return None
            
            # 使用密码验证工具函数
            is_valid = compare_password(password, password_hashed, password_salt)
            
            if is_valid:
                # 验证成功，返回账户信息（不包含密码和盐）
                return {
                    "id": account["id"],
                    "name": account["name"],
                    "email": account["email"],
                    "status": account["status"],
                    "created_at": account["created_at"],
                    "updated_at": account["updated_at"],
                }
            else:
                logger.warning("Verify password failed: wrong password name=%s", name)
                return None
        except RuntimeError:
            raise
        except Exception as e:
            logger.exception("Verify password error: name=%s", name)
            return None

    async def ensure_account_for_scai_sso(
        self,
        *,
        user_id: Optional[str],
        name: str,
        email: Optional[str],
    ) -> dict:
        """Resolve or create an Agent account for ScAI SSO login."""
        normalized_name = (name or "").strip()
        if not normalized_name:
            raise ValueError("invalid_name")

        normalized_email = (email or "").strip()
        normalized_user_id = (user_id or "").strip() or None

        account = None
        if normalized_user_id:
            account = await self.get_account_by_id(normalized_user_id)

        if not account:
            account = await self.get_account_by_name(normalized_name)

        if account:
            logger.info(
                "Resolve SSO account by existing record: request_user_id=%s resolved_user_id=%s name=%s",
                normalized_user_id,
                account.get("id"),
                normalized_name,
            )
            return account

        target_user_id = normalized_user_id or str(uuid.uuid4())
        password_hashed, password_salt = self._build_sso_password()

        client = await get_client()
        if not client:
            raise RuntimeError("clickhouse_unavailable")

        try:
            escaped_id = escape_sql_string(target_user_id)
            escaped_name = escape_sql_string(normalized_name)
            escaped_email = escape_sql_string(normalized_email)
            escaped_password_hashed = escape_sql_string(password_hashed)
            escaped_password_salt = escape_sql_string(password_salt)

            client.command(
                "INSERT INTO account "
                "(id, name, email, status, password, password_salt, create_at, updated_at) "
                f"VALUES ('{escaped_id}', '{escaped_name}', '{escaped_email}', '1', "
                f"'{escaped_password_hashed}', '{escaped_password_salt}', now(), now())"
            )
            logger.info("Create SSO account success: user_id=%s name=%s", target_user_id, normalized_name)
        except RuntimeError:
            raise
        except Exception:
            logger.exception(
                "Create SSO account failed: user_id=%s name=%s",
                target_user_id,
                normalized_name,
            )
            raise
        finally:
            await close_client(client)

        created_account = await self.get_account_by_id(target_user_id)
        if not created_account:
            raise RuntimeError("sso_account_create_failed")

        return created_account

    def _build_sso_password(self) -> tuple[str, str]:
        """Generate a valid but unknown password hash for SSO-created accounts."""
        salt = secrets.token_bytes(16)
        password = f"sso_{uuid.uuid4().hex}"
        password_hashed = hash_password(password, salt)

        return (
            base64.b64encode(password_hashed).decode("utf-8"),
            base64.b64encode(salt).decode("utf-8"),
        )


# 全局单例
account_manager = AccountManager()
