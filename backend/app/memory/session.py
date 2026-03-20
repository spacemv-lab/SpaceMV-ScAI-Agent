"""
会话存储

管理聊天会话和消息历史
"""
import json
import logging
from datetime import datetime
from typing import Optional

from app.memory.database import get_client, close_client

logger = logging.getLogger(__name__)


def escape_sql_string(s: str) -> str:
    """转义 SQL 字符串中的特殊字符"""
    return s.replace("\\", "\\\\").replace("'", "\\'")


class SessionStore:
    """会话存储管理器"""
    
    def __init__(self):
        self._initialized = False
        # 内存缓存（用于 ClickHouse 不可用时）
        self._sessions: dict[str, dict] = {}
        self._messages: dict[str, list[dict]] = {}

    async def _ensure_tables(self):
        """确保表存在"""
        if self._initialized:
            return
        
        client = await get_client()
        if client:
            try:
                # 会话表
                client.command("""
                    CREATE TABLE IF NOT EXISTS sessions (
                        id String,
                        user_id String,
                        title String,
                        created_at DateTime DEFAULT now(),
                        updated_at DateTime DEFAULT now()
                    ) ENGINE = MergeTree()
                    ORDER BY (user_id, created_at, id)
                """)
                
                # 消息表
                client.command("""
                    CREATE TABLE IF NOT EXISTS messages (
                        id String,
                        session_id String,
                        user_id String,
                        role String,
                        content String,
                        reasoning String DEFAULT '',
                        tasks String DEFAULT '',
                        tool_calls String DEFAULT '',
                        created_at DateTime DEFAULT now()
                    ) ENGINE = MergeTree()
                    ORDER BY (user_id, session_id, created_at)
                """)
                
                # 添加新字段（如果表已存在但没有这些字段）
                try:
                    client.command("ALTER TABLE messages ADD COLUMN IF NOT EXISTS reasoning String DEFAULT ''")
                    client.command("ALTER TABLE messages ADD COLUMN IF NOT EXISTS tasks String DEFAULT ''")
                    client.command("ALTER TABLE messages ADD COLUMN IF NOT EXISTS tool_calls String DEFAULT ''")
                except Exception as e:
                    logger.debug("Add messages columns skipped: %s", e)
                
                self._initialized = True
            except Exception as e:
                logger.exception("Create session/message tables failed")
            finally:
                await close_client(client)
    
    async def list_sessions(self, user_id: str, limit: int = 50, offset: int = 0) -> list[dict]:
        """获取会话列表"""
        await self._ensure_tables()
        
        client = await get_client()
        if client:
            try:
                escaped_user_id = escape_sql_string(user_id)
                result = client.query(f"""
                    SELECT id, title, created_at, updated_at
                    FROM sessions
                    WHERE user_id = '{escaped_user_id}'
                    ORDER BY updated_at DESC
                    LIMIT {limit} OFFSET {offset}
                """)
                
                sessions = []
                for row in result.named_results():
                    sessions.append({
                        "id": row["id"],
                        "title": row["title"],
                        "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], 'isoformat') else str(row["created_at"]),
                        "updated_at": row["updated_at"].isoformat() if hasattr(row["updated_at"], 'isoformat') else str(row["updated_at"]),
                        "message_count": 0,
                    })
                return sessions
            except Exception as e:
                logger.exception("List sessions failed: user_id=%s", user_id)
            finally:
                await close_client(client)
        
        # 使用内存缓存
        sessions = list(self._sessions.values())
        sessions = [s for s in sessions if s.get("user_id") == user_id]
        sessions.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        return sessions[offset:offset + limit]
    
    async def create_session(self, user_id: str, session_id: str, title: str) -> dict:
        """创建新会话"""
        await self._ensure_tables()
        
        now = datetime.now()
        session = {
            "id": session_id,
            "user_id": user_id,
            "title": title,
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "message_count": 0,
        }
        
        client = await get_client()
        if client:
            try:
                escaped_user_id = escape_sql_string(user_id)
                escaped_session_id = escape_sql_string(session_id)
                escaped_title = escape_sql_string(title)
                client.command(f"INSERT INTO sessions (id, user_id, title) VALUES ('{escaped_session_id}', '{escaped_user_id}', '{escaped_title}')")
            except Exception as e:
                logger.exception("Create session failed: user_id=%s session_id=%s", user_id, session_id)
            finally:
                await close_client(client)
        
        # 同时更新内存缓存
        self._sessions[session_id] = session
        self._messages[session_id] = []
        
        return session
    
    async def get_session(self, user_id: str, session_id: str) -> Optional[dict]:
        """获取会话详情（含消息历史）"""
        await self._ensure_tables()
        
        client = await get_client()
        if client:
            try:
                escaped_user_id = escape_sql_string(user_id)
                escaped_session_id = escape_sql_string(session_id)
                # 获取会话
                result = client.query(
                    f"SELECT id, title, created_at, updated_at FROM sessions WHERE user_id = '{escaped_user_id}' AND id = '{escaped_session_id}'"
                )
                rows = list(result.named_results())
                if not rows:
                    return None
                
                row = rows[0]
                session = {
                    "id": row["id"],
                    "title": row["title"],
                    "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], 'isoformat') else str(row["created_at"]),
                    "updated_at": row["updated_at"].isoformat() if hasattr(row["updated_at"], 'isoformat') else str(row["updated_at"]),
                }
                
                # 获取消息
                messages = client.query(
                    f"SELECT id, role, content, reasoning, tasks, tool_calls, created_at FROM messages WHERE user_id = '{escaped_user_id}' AND session_id = '{escaped_session_id}' ORDER BY created_at"
                )
                
                session["messages"] = []
                for msg in messages.named_results():
                    try:
                        message_data = {
                            "id": msg["id"],
                            "role": msg["role"],
                            "content": msg["content"],
                            "created_at": msg["created_at"].isoformat() if hasattr(msg["created_at"], 'isoformat') else str(msg["created_at"]),
                        }
                        if "reasoning" in msg and msg["reasoning"] is not None:
                            message_data["reasoning"] = str(msg["reasoning"])
                        
                        # 解析 tasks
                        if msg.get("tasks"):
                            try:
                                message_data["tasks"] = json.loads(msg["tasks"])
                            except Exception as e:
                                logger.debug("Parse tasks failed for message_id=%s: %s", msg.get("id"), e)
                        
                        # 解析 tool_calls
                        if msg.get("tool_calls"):
                            try:
                                message_data["tool_calls"] = json.loads(msg["tool_calls"])
                            except Exception as e:
                                logger.debug("Parse tool_calls failed for message_id=%s: %s", msg.get("id"), e)
                        
                        session["messages"].append(message_data)
                    except Exception as e:
                        logger.debug("Process message row failed: %s", e)
                        continue
                
                session["message_count"] = len(session["messages"])
                
                # 更新内存缓存
                self._sessions[session_id] = {
                    "id": session["id"],
                    "title": session["title"],
                    "created_at": session["created_at"],
                    "updated_at": session["updated_at"],
                    "message_count": session["message_count"],
                    "user_id": user_id,
                }
                self._messages[session_id] = session["messages"]
                
                return session
            except Exception as e:
                logger.exception("Get session failed: user_id=%s session_id=%s", user_id, session_id)
            finally:
                await close_client(client)
        
        # 使用内存缓存（数据库不可用时）
        cached_session = self._sessions.get(session_id)
        if cached_session and cached_session.get("user_id") == user_id:
            session = cached_session.copy()
            session["messages"] = self._messages.get(session_id, [])
            return session
        
        return None
    
    async def update_session(self, user_id: str, session_id: str, title: Optional[str] = None) -> Optional[dict]:
        """更新会话"""
        session = await self.get_session(user_id, session_id)
        if not session:
            return None
        
        if title:
            session["title"] = title
            session["updated_at"] = datetime.now().isoformat()
            
            if session_id in self._sessions:
                self._sessions[session_id]["title"] = title
                self._sessions[session_id]["updated_at"] = session["updated_at"]
            
            client = await get_client()
            if client:
                try:
                    escaped_user_id = escape_sql_string(user_id)
                    escaped_session_id = escape_sql_string(session_id)
                    escaped_title = escape_sql_string(title)
                    client.command(
                        f"ALTER TABLE sessions UPDATE title = '{escaped_title}', updated_at = now() WHERE user_id = '{escaped_user_id}' AND id = '{escaped_session_id}'"
                    )
                except Exception as e:
                    logger.exception("Update session failed: user_id=%s session_id=%s", user_id, session_id)
                finally:
                    await close_client(client)
        
        return session
    
    async def delete_session(self, user_id: str, session_id: str) -> bool:
        """删除会话"""
        client = await get_client()
        if client:
            try:
                escaped_user_id = escape_sql_string(user_id)
                escaped_session_id = escape_sql_string(session_id)
                client.command(f"ALTER TABLE messages DELETE WHERE user_id = '{escaped_user_id}' AND session_id = '{escaped_session_id}'")
                client.command(f"ALTER TABLE sessions DELETE WHERE user_id = '{escaped_user_id}' AND id = '{escaped_session_id}'")
            except Exception as e:
                logger.exception("Delete session failed: user_id=%s session_id=%s", user_id, session_id)
            finally:
                await close_client(client)
        
        # 从内存缓存删除
        self._sessions.pop(session_id, None)
        self._messages.pop(session_id, None)
        
        return True
    
    async def add_message(
        self,
        user_id: str,
        session_id: str,
        role: str,
        content: str,
        reasoning: Optional[str] = None,
        tasks: Optional[list] = None,
    ) -> dict:
        """添加消息"""
        from uuid import uuid4
        
        message_id = str(uuid4())
        now = datetime.now()
        
        message = {
            "id": message_id,
            "role": role,
            "content": content,
            "created_at": now.isoformat(),
        }
        if reasoning is not None:
            message["reasoning"] = str(reasoning)
        
        if tasks:
            message["tasks"] = tasks
        
        # 更新内存缓存
        if session_id not in self._messages:
            self._messages[session_id] = []
        self._messages[session_id].append(message)
        
        # 更新会话时间
        if session_id in self._sessions:
            self._sessions[session_id]["updated_at"] = now.isoformat()
        
        client = await get_client()
        if client:
            try:
                escaped_message_id = escape_sql_string(message_id)
                escaped_user_id = escape_sql_string(user_id)
                escaped_session_id = escape_sql_string(session_id)
                escaped_role = escape_sql_string(role)
                escaped_content = escape_sql_string(content)
                escaped_reasoning = escape_sql_string(str(reasoning or ""))
                escaped_tasks = escape_sql_string(json.dumps(tasks) if tasks else '')
                
                client.command(
                    "INSERT INTO messages (id, user_id, session_id, role, content, reasoning, tasks) "
                    f"VALUES ('{escaped_message_id}', '{escaped_user_id}', '{escaped_session_id}', "
                    f"'{escaped_role}', '{escaped_content}', '{escaped_reasoning}', '{escaped_tasks}')"
                )
                client.command(
                    f"ALTER TABLE sessions UPDATE updated_at = now() WHERE user_id = '{escaped_user_id}' AND id = '{escaped_session_id}'"
                )
            except Exception as e:
                logger.exception("Add message failed: user_id=%s session_id=%s", user_id, session_id)
            finally:
                await close_client(client)
        
        return message
    
    async def get_messages(
        self,
        session_id: str,
        user_id: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> list[dict]:
        """获取会话消息"""
        cached_session = self._sessions.get(session_id)
        if session_id in self._messages and (
            user_id is None or (cached_session and cached_session.get("user_id") == user_id)
        ):
            messages = self._messages[session_id]
            return messages[-limit:] if limit else messages

        if user_id:
            session = await self.get_session(user_id=user_id, session_id=session_id)
            if session:
                messages = session.get("messages", [])
                return messages[-limit:] if limit else messages
        
        return []


# 全局单例
session_store = SessionStore()
