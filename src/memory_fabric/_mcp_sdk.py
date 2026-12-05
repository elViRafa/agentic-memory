"""Bridge the optional MCP SDK's high-level v1 and v2 server APIs."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from importlib import import_module
from typing import TYPE_CHECKING, Any

from memory_fabric.version import __version__


def _load_server_sdk() -> tuple[int, Any]:
    for major, suffix in ((2, "mcpserver"), (1, "fastmcp")):
        module = f"mcp.server.{suffix}"
        try:
            return major, import_module(module)
        except ModuleNotFoundError as exc:
            if exc.name not in {"mcp", module}:
                raise
    return 0, None


SDK_MAJOR, _SDK = _load_server_sdk()
_SERVER: Any = None
_TOOL_ERROR: Any = None
_SECURITY: Any = None

if SDK_MAJOR:
    _SECURITY = import_module("mcp.server.transport_security").TransportSecuritySettings
if SDK_MAJOR == 1:
    _SERVER = _SDK.FastMCP
elif SDK_MAJOR == 2:
    _SERVER = _SDK.MCPServer
    _TOOL_ERROR = import_module("mcp.server.mcpserver.exceptions").ToolError

if TYPE_CHECKING:
    Context = Any
else:
    Context = _SDK.Context if _SDK is not None else None


def create_server() -> Any:
    if _SERVER is None:
        return None
    params = inspect.signature(_SERVER).parameters
    options = {"version": __version__} if "version" in params else {}
    server = _SERVER("Memory Fabric", **options)
    if SDK_MAJOR == 1 and "version" not in options:
        # Older FastMCP releases supply the version through the low-level server.
        server._mcp_server.version = __version__
    return server


def tool_handler(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Keep validation errors actionable on v2 while preserving direct calls."""
    if SDK_MAJOR != 2:
        return fn
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def call_async(*args: Any, **kwargs: Any) -> Any:
            try:
                return await fn(*args, **kwargs)
            except (ValueError, FileNotFoundError, PermissionError) as exc:
                raise _TOOL_ERROR(str(exc)) from exc

        return call_async

    @functools.wraps(fn)
    def call(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except (ValueError, FileNotFoundError, PermissionError) as exc:
            raise _TOOL_ERROR(str(exc)) from exc

    return call


def workspace_resource_options() -> dict[str, Any]:
    if SDK_MAJOR != 2:
        return {}
    security = import_module("mcp.server.mcpserver.resources.templates").ResourceSecurity
    # The established URI contract carries an absolute workspace path. Keep
    # the SDK's traversal and NUL checks and the handler's cwd validation.
    return {"security": security(reject_absolute_paths=False)}


def run_server(server: Any, transport: str, host: str, port: int, allow_all: bool) -> None:
    if transport == "stdio":
        server.run(transport="stdio")
        return

    security = (
        _SECURITY(
            enable_dns_rebinding_protection=False,
            allowed_hosts=["*"],
            allowed_origins=["*"],
        )
        if allow_all
        else None
    )
    if SDK_MAJOR == 2:
        # The v2 settings live on the transport rather than on the server.
        server.run(transport="sse", host=host, port=port, transport_security=security)
        return
    server.settings.host = host
    server.settings.port = port
    if security is not None:
        server.settings.transport_security = security
    server.run(transport="sse")
