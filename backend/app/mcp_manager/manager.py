"""
MCP 服务管理器。
负责加载配置、连接 MCP stdio 服务并注册工具。
"""

import logging
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, Optional

import yaml
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.config import settings

logger = logging.getLogger(__name__)

PYTHON_COMMAND_ALIASES = {"python", "python3", "py"}
MCP_PYTHON_PLACEHOLDERS = {"${MCP_PYTHON_PATH}", "$MCP_PYTHON_PATH"}


class MCPManager:
    """MCP 服务统一管理器。"""

    def __init__(self, config_path: Optional[str] = None):
        if config_path is None:
            possible_paths = [
                "config.yaml",
                "../config.yaml",
                "../../config.yaml",
            ]
            config_path = None
            for path in possible_paths:
                config_file = Path(path)
                if config_file.exists():
                    config_path = str(config_file.absolute())
                    logger.info("Found MCP config file: %s", config_path)
                    break
            if config_path is None:
                logger.warning("config.yaml not found, MCP services will not be loaded")
                config_path = "config.yaml"

        self.config_path = config_path
        self.exit_stack = AsyncExitStack()
        self.sessions: dict[str, ClientSession] = {}
        self.tools_map: dict[str, dict] = {}
        self.services: dict[str, dict] = {}

    def _resolve_command(self, command: Optional[str]) -> str:
        """
        解析 MCP 启动命令：
        - 空值或 python/python3/py -> 使用当前后端 Python 解释器
        - ${MCP_PYTHON_PATH} 占位符 -> 使用配置解释器
        """
        if command is None:
            return settings.mcp_python_path

        normalized = str(command).strip()
        if not normalized:
            return settings.mcp_python_path

        if normalized in MCP_PYTHON_PLACEHOLDERS:
            return settings.mcp_python_path

        if normalized.lower() in PYTHON_COMMAND_ALIASES:
            return settings.mcp_python_path

        return normalized

    async def initialize(self):
        """初始化：加载配置并连接所有 MCP 服务。"""
        await self.exit_stack.__aenter__()

        config_file = Path(self.config_path)
        if config_file.exists():
            with open(config_file, "r", encoding="utf-8") as file:
                config = yaml.safe_load(file) or {}

            mcp_servers = config.get("mcp_servers", [])
            for server_config in mcp_servers:
                try:
                    await self._connect_server(server_config)
                except Exception:
                    logger.exception(
                        "Failed to connect MCP service: %s", server_config.get("name")
                    )

    async def _connect_server(self, config: dict):
        """连接单个 MCP 服务。"""
        service_id = config.get("id")
        name = config.get("name")
        transport = config.get("transport") or config.get("type", "stdio")
        raw_command = config.get("command")
        command = self._resolve_command(raw_command)
        args = config.get("args", [])
        env = config.get("env")

        if transport != "stdio":
            logger.warning("Unsupported MCP transport: %s", transport)
            return

        if raw_command != command:
            logger.info(
                "Resolved MCP command for [%s]: %s -> %s",
                name or service_id or "unknown",
                raw_command,
                command,
            )

        server_params = StdioServerParameters(
            command=command,
            args=args,
            env=env,
        )

        stdio_transport = await self.exit_stack.enter_async_context(stdio_client(server_params))
        stdio, write = stdio_transport
        session = await self.exit_stack.enter_async_context(ClientSession(stdio, write))

        await session.initialize()
        response = await session.list_tools()

        service_id = service_id or name
        self.sessions[service_id] = session
        self.services[service_id] = {
            "id": service_id,
            "name": name,
            "transport": transport,
            "command": command,
            "args": args,
            "env": env,
            "status": "connected",
            "tools_count": len(response.tools),
        }

        for tool in response.tools:
            self.tools_map[tool.name] = {
                "service": service_id,
                "tool": tool,
                "description": tool.description or "",
                "parameters": tool.inputSchema if hasattr(tool, "inputSchema") else {},
                "output_schema": tool.outputSchema if hasattr(tool, "outputSchema") else {},
            }

        logger.info("Connected MCP service [%s], tools=%d", name, len(response.tools))

    async def cleanup(self):
        """清理所有连接。"""
        await self.exit_stack.aclose()
        self.sessions.clear()
        self.tools_map.clear()
        self.services.clear()

    async def add_service(
        self,
        service_id: str,
        name: str,
        transport: str,
        command: str,
        args: list[str],
        env: Optional[dict[str, str]] = None,
    ) -> dict:
        """动态添加 MCP 服务。"""
        config = {
            "id": service_id,
            "name": name,
            "transport": transport,
            "command": command,
            "args": args,
            "env": env,
        }

        await self._connect_server(config)
        return self.services.get(service_id, {})

    async def remove_service(self, service_id: str) -> bool:
        """移除 MCP 服务。"""
        if service_id not in self.services:
            return False

        tools_to_remove = [
            name for name, info in self.tools_map.items() if info.get("service") == service_id
        ]
        for tool_name in tools_to_remove:
            del self.tools_map[tool_name]

        del self.services[service_id]
        self.sessions.pop(service_id, None)
        return True

    async def list_services(self) -> list[dict]:
        """获取所有服务列表。"""
        return list(self.services.values())

    async def get_service(self, service_id: str) -> Optional[dict]:
        """获取指定服务。"""
        return self.services.get(service_id)

    async def get_service_tools(self, service_id: str) -> Optional[list[dict]]:
        """获取指定服务的工具列表。"""
        if service_id not in self.services:
            return None

        return [
            {
                "name": name,
                "description": info.get("description", ""),
                "parameters": info.get("parameters", {}),
            }
            for name, info in self.tools_map.items()
            if info.get("service") == service_id
        ]

    async def reconnect_service(self, service_id: str) -> bool:
        """重新连接服务。"""
        if service_id not in self.services:
            return False

        config = self.services[service_id]
        await self.remove_service(service_id)

        try:
            await self._connect_server(
                {
                    "id": service_id,
                    "name": config["name"],
                    "transport": config["transport"],
                    "command": config["command"],
                    "args": config["args"],
                    "env": config.get("env"),
                }
            )
            return True
        except Exception:
            return False

    def get_all_tools(self) -> dict[str, dict]:
        """获取所有可用工具。"""
        return self.tools_map

    def get_tool(self, tool_name: str) -> Optional[dict]:
        """获取指定工具。"""
        return self.tools_map.get(tool_name)

    async def call_tool(self, tool_name: str, arguments: dict) -> Any:
        """调用指定工具。"""
        tool_info = self.tools_map.get(tool_name)
        if not tool_info:
            raise ValueError(f"Tool not found: {tool_name}")

        service_id = tool_info["service"]
        session = self.sessions.get(service_id)
        if not session:
            raise ValueError(f"Service not connected: {service_id}")

        return await session.call_tool(tool_name, arguments)


# 全局单例
mcp_manager = MCPManager()
