"""MCP resource templates for startup context and discovery."""

from __future__ import annotations

import urllib.parse

from memory_fabric._mcp_sdk import SDK_MAJOR, Context
from memory_fabric._mcp_tools import _context_resource_served, _safe_cwd
from memory_fabric.diary.instrument import mcp_request_client
from memory_fabric.paths import local_memory_dir
from memory_fabric.storage import (
    read_combined_context,
)


def _resource_cwd(encoded_cwd: str, context: Context) -> str:
    # V2 decodes RFC 6570 parameters during template matching.
    return (
        encoded_cwd if SDK_MAJOR == 2 and context is not None else urllib.parse.unquote(encoded_cwd)
    )


def memory_context_resource(encoded_cwd: str, context: Context = None) -> str:
    """Return the full assembled memory context for the given project.

    The ``encoded_cwd`` path segment must be the project root encoded with
    ``urllib.parse.quote(cwd, safe="")``.  MCP clients that auto-fetch
    resources will call this before the first agent message, giving agents
    memory context without requiring any explicit tool invocation.

    If ``.ai-memory/`` has not been initialized, returns an advisory message
    instead of raising an error so that clients do not show error dialogs.
    """
    cwd = _resource_cwd(encoded_cwd, context)
    try:
        safe = _safe_cwd(cwd)
    except ValueError as exc:
        return f"# Memory Fabric\n\nInvalid project path: {exc}"
    memory_dir = local_memory_dir(safe)
    if not memory_dir.exists():
        return (
            f"# Memory Fabric\n\n"
            f"No memory initialized at: `{safe}`\n\n"
            f"Run `ai-memory init` or call `initialize_memory_fabric_tool` to get started."
        )
    with mcp_request_client(context):
        bundle = read_combined_context(safe)
    _context_resource_served.add(safe)
    return bundle["text"]


def memory_index_resource(encoded_cwd: str, context: Context = None) -> str:
    """Return the memory index file for the given project.

    Returns only ``index.md`` — a small section map that lets agents and
    users quickly see what memory categories exist without paying the token
    cost of loading the full context bundle.
    """
    cwd = _resource_cwd(encoded_cwd, context)
    try:
        safe = _safe_cwd(cwd)
    except ValueError as exc:
        return f"# Memory Fabric Index\n\nInvalid project path: {exc}"
    memory_dir = local_memory_dir(safe)
    index_path = memory_dir / "index.md"
    if not index_path.exists():
        return (
            f"# Memory Fabric Index\n\n"
            f"No index found at: `{safe}`\n\n"
            f"Run `ai-memory init` or call `initialize_memory_fabric_tool` to create it."
        )
    return index_path.read_text(encoding="utf-8")
