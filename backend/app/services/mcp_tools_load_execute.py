"""
MCP Tools Discovery and Execution Service

Architecture: a single daemon thread runs a dedicated asyncio event loop that
owns all MCP server subprocesses and sessions.  Tool calls from any thread
(FastAPI worker threads, LangChain agent threads, etc.) are dispatched to that
loop via run_coroutine_threadsafe, which is the standard cross-thread async
dispatch pattern.  The loop is started when the module is imported and lives for
the entire process lifetime.
"""

import asyncio
import json
import logging
import threading
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from langchain_core.tools import StructuredTool
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Dedicated background event loop – started once at module import time.
# ---------------------------------------------------------------------------

_bg_loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()


def _start_bg_loop() -> None:
    asyncio.set_event_loop(_bg_loop)
    _bg_loop.run_forever()


_bg_thread = threading.Thread(target=_start_bg_loop, daemon=True, name="mcp-event-loop")
_bg_thread.start()

# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------

_mcp_cache: dict[str, Any] = {
    "tools": {},
    "initialized": False,
}
_init_lock = threading.Lock()


# ---------------------------------------------------------------------------
# MCPToolsLoader
# ---------------------------------------------------------------------------

class MCPToolsLoader:
    """Manages MCP server lifecycle and tool discovery on the background loop."""

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self.mcp_config_path = Path(__file__).resolve().parents[1] / "mcp.json"
        self.tools: dict[str, StructuredTool] = {}
        self.mcp_config: dict[str, Any] = {}
        self.sessions: dict[str, ClientSession] = {}
        self._exit_stack = AsyncExitStack()

    def load_config(self) -> bool:
        if not self.mcp_config_path.exists():
            self.logger.warning(f"MCP config not found at {self.mcp_config_path}")
            return False
        try:
            with open(self.mcp_config_path, "r", encoding="utf-8") as f:
                self.mcp_config = json.load(f)
            self.logger.debug("MCP config loaded", extra={"servers": list(self.mcp_config.get("mcpServers", {}).keys())})
            return True
        except Exception as exc:  # noqa: BLE001
            self.logger.error(f"Failed to load MCP config: {exc}")
            return False

    async def connect_to_server(self, server_name: str, server_config: dict) -> ClientSession | None:
        try:
            command = server_config.get("command")
            if not command:
                self.logger.error(f"Server {server_name} has no command")
                return None
            params = StdioServerParameters(
                command=command,
                args=server_config.get("args", []),
                env=server_config.get("env") or None,
            )
            read, write = await self._exit_stack.enter_async_context(stdio_client(params))
            session = await self._exit_stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            self.sessions[server_name] = session
            self.logger.debug(f"Connected to MCP server {server_name}")
            return session
        except Exception as exc:  # noqa: BLE001
            self.logger.error(f"Failed to connect to MCP server {server_name}: {exc}")
            return None

    async def discover_tools(self, server_name: str, session: ClientSession) -> dict[str, Any]:
        try:
            tools_response = await session.list_tools()
            return {
                t.name: {"name": t.name, "description": t.description, "input_schema": t.inputSchema}
                for t in tools_response.tools
            }
        except Exception as exc:  # noqa: BLE001
            self.logger.error(f"Failed to discover tools from {server_name}: {exc}")
            return {}

    async def call_tool(self, server_name: str, tool_name: str, **kwargs) -> dict[str, Any]:
        if server_name not in self.sessions:
            return {"error": f"No session for {server_name}"}
        try:
            result = await self.sessions[server_name].call_tool(tool_name, kwargs)
            return result.model_dump() if hasattr(result, "model_dump") else result
        except Exception as exc:  # noqa: BLE001
            self.logger.error(f"Failed to call tool {tool_name} on {server_name}: {exc}")
            return {"error": str(exc)}

    def create_langchain_tool(self, server_name: str, tool_name: str, description: str) -> StructuredTool:
        def tool_func(file_path: str = "") -> str:
            """Dispatch MCP call onto the dedicated background event loop."""
            if _bg_loop.is_closed():
                return json.dumps({"error": "MCP background loop is closed"})

            future = asyncio.run_coroutine_threadsafe(
                self.call_tool(server_name, tool_name, file_path=file_path),
                _bg_loop,
            )
            try:
                result = future.result(timeout=60)
            except TimeoutError:
                return json.dumps({"error": "MCP tool call timed out"})
            except Exception as exc:  # noqa: BLE001
                return json.dumps({"error": str(exc)})

            return json.dumps(result) if isinstance(result, dict) else str(result)

        return StructuredTool.from_function(
            name=tool_name,
            func=tool_func,
            description=description or f"Execute MCP tool: {tool_name}",
        )

    async def load_all_tools(self) -> dict[str, StructuredTool]:
        self.logger.debug("Loading all MCP tools on background loop")
        if not self.load_config():
            return {}

        mcp_servers = self.mcp_config.get("mcpServers", {})
        if not mcp_servers:
            self.logger.info("No MCP servers configured")
            return {}

        for server_name, server_config in mcp_servers.items():
            session = await self.connect_to_server(server_name, server_config)
            if not session:
                continue
            tools_dict = await self.discover_tools(server_name, session)
            for tool_name, tool_info in tools_dict.items():
                full_tool_name = f"mcp_{server_name}_{tool_name}"
                self.tools[full_tool_name] = self.create_langchain_tool(
                    server_name, tool_name, tool_info.get("description", "")
                )
                self.logger.debug(f"Registered MCP tool {full_tool_name}")

        self.logger.info(f"Loaded {len(self.tools)} MCP tools")
        return self.tools

    def shutdown(self) -> None:
        future = asyncio.run_coroutine_threadsafe(self._exit_stack.aclose(), _bg_loop)
        try:
            future.result(timeout=10)
        except Exception as exc:  # noqa: BLE001
            self.logger.error(f"Error during MCP shutdown: {exc}")
        self.sessions.clear()
        self.tools.clear()


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

_mcp_loader: MCPToolsLoader | None = None


def get_mcp_loader() -> MCPToolsLoader:
    global _mcp_loader  # noqa: PLW0603
    if _mcp_loader is None:
        _mcp_loader = MCPToolsLoader()
    return _mcp_loader


def load_mcp_tools_sync() -> dict[str, StructuredTool]:
    """Synchronously load all MCP tools (safe to call from any thread)."""
    with _init_lock:
        if _mcp_cache["initialized"]:
            return _mcp_cache["tools"]

        loader = get_mcp_loader()
        future = asyncio.run_coroutine_threadsafe(loader.load_all_tools(), _bg_loop)
        try:
            tools = future.result(timeout=30)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"MCP tool loading failed: {exc}")
            tools = {}

        _mcp_cache["tools"] = tools
        _mcp_cache["initialized"] = True
        return tools


async def load_mcp_tools() -> dict[str, StructuredTool]:
    """Async entry point – delegates to the sync loader so the bg loop is used."""
    return load_mcp_tools_sync()


def get_cached_mcp_tools() -> dict[str, StructuredTool]:
    return _mcp_cache.get("tools", {})


def shutdown_mcp_tools() -> None:
    loader = get_mcp_loader()
    loader.shutdown()
    _mcp_cache["initialized"] = False
