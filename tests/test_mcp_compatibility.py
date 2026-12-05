"""Real MCP sessions exercise attribution and the public transport contracts."""

from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import sys
import urllib.parse
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from test_mcp_contract import mcp_session, structured

from memory_fabric import server
from memory_fabric.cli import main
from memory_fabric.diary.consent import approve, diary_dir
from memory_fabric.diary.instrument import record_session_start
from memory_fabric.storage import initialize_memory_fabric
from memory_fabric.version import __version__

pytestmark = pytest.mark.skipif(server.mcp is None, reason="optional SDK unavailable")


def test_doctor_recognizes_installed_sdk(tmp_path: Path, capsys) -> None:
    cwd = str(tmp_path)
    initialize_memory_fabric(cwd)
    assert main(["--cwd", cwd, "--json", "doctor", "--offline"]) == 0
    warnings = json.loads(capsys.readouterr().out)["warnings"]
    assert not any("MCP server tools will be unavailable" in warning for warning in warnings)


def _events() -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for path in sorted(diary_dir().glob("*.jsonl"))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


def test_identity_is_canonical_and_request_local(tmp_path: Path, monkeypatch) -> None:
    from mcp.types import Implementation

    cwd = str(tmp_path / "workspace")
    initialize_memory_fabric(cwd)
    monkeypatch.setenv("MEMORY_FABRIC_HOME", str(tmp_path / "diary-home"))
    monkeypatch.delenv("MEMORY_FABRIC_DIARY")
    assert approve(level="counts", confirmed=True)["changed"]
    record_session_start(cwd, client="Cline")

    async def exercise() -> None:
        async def call(name: str, mode: str) -> None:
            async with mcp_session(Implementation(name=name, version="1"), mode=mode) as client:
                schemas = await client.list_tools()
                tool = next(item for item in schemas.tools if item.name == "read_section_tool")
                assert "context" not in tool.model_dump(by_alias=True)["inputSchema"]["properties"]
                reply = await client.call_tool(
                    "read_section_tool", {"cwd": cwd, "section": "index"}
                )
                assert structured(reply)["section"] == "index"

        await asyncio.gather(call("Windsurf", "legacy"), call("Claude Desktop", "legacy"))
        if server.SDK_MAJOR == 2:
            await call("Antigravity", "2026-07-28")
        else:
            await call("Antigravity", "legacy")
        await call("other-client-that-must-stay-private", "legacy")
        async with mcp_session() as client:
            reply = await client.call_tool("read_section_tool", {"cwd": cwd, "section": "index"})
            assert structured(reply)["section"] == "index"

    asyncio.run(exercise())
    clients = [event["client"] for event in _events() if event.get("name") == "read_section_tool"]
    assert set(clients[:2]) == {"windsurf", "claude-desktop"}
    # An unrecognized SDK identity is normalized, while absent agent context
    # still lets the established hook marker attribute direct calls.
    assert clients[2:4] == ["antigravity", "unknown"]
    assert clients[4] in {"unknown", "cline"}  # SDK may supply its generic client name.
    server.read_section_tool(cwd, section="index")
    assert _events()[-1]["client"] == "cline"
    assert "other-client-that-must-stay-private" not in str(_events())
    count = len(_events())
    monkeypatch.setenv("MEMORY_FABRIC_DIARY", "0")
    asyncio.run(exercise())
    assert len(_events()) == count


@asynccontextmanager
async def _connect(transport: Any, mode: str = "legacy"):
    if server.SDK_MAJOR == 2:
        from mcp import Client

        async with Client(transport, mode=mode) as client:
            yield client, client.server_info
    else:
        from mcp import ClientSession

        async with transport as (incoming, outgoing), ClientSession(incoming, outgoing) as client:
            hello = await client.initialize()
            yield client, hello.serverInfo


async def _exercise_transport(transport: Any, cwd: str, mode: str = "legacy") -> None:
    from pydantic import AnyUrl

    async with _connect(transport, mode) as (client, identity):
        result = await client.call_tool("read_global_memory_tool", {})
        assert structured(result)["section"] == "global/directives"
        if mode == "legacy":
            assert identity.version == __version__
        else:
            assert result.meta["io.modelcontextprotocol/serverInfo"]["version"] == __version__
        encoded = urllib.parse.quote(cwd, safe="")
        uri = f"memory-fabric://context/{encoded}"
        resource = await client.read_resource(uri if server.SDK_MAJOR == 2 else AnyUrl(uri))
        assert "memory-fabric:" in resource.contents[0].text


def test_stdio_wire_contract(tmp_path: Path) -> None:
    from mcp import StdioServerParameters
    from mcp.client.stdio import stdio_client

    cwd = str(tmp_path / "workspace%2e")
    initialize_memory_fabric(cwd)

    async def exercise() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "memory_fabric.server"],
            env={"MEMORY_FABRIC_DIARY": "0", "MEMORY_FABRIC_HOME": str(tmp_path / "app-home")},
        )
        await _exercise_transport(stdio_client(params), cwd)
        if server.SDK_MAJOR == 2:
            await _exercise_transport(stdio_client(params), cwd, "2026-07-28")

    asyncio.run(asyncio.wait_for(exercise(), timeout=25))


def test_sse_wire_contract(tmp_path: Path) -> None:
    from mcp.client.sse import sse_client

    cwd = str(tmp_path / "workspace")
    initialize_memory_fabric(cwd)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    async def exercise() -> None:
        for _ in range(150):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    break
            except OSError:
                await asyncio.sleep(0.05)
        else:
            raise AssertionError("The local MCP SSE server did not start")
        await _exercise_transport(sse_client(f"http://127.0.0.1:{port}/sse"), cwd)

    with subprocess.Popen(
        [sys.executable, "-m", "memory_fabric.server", "--transport", "sse", "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    ) as process:
        try:
            asyncio.run(asyncio.wait_for(exercise(), timeout=20))
        finally:
            process.terminate()
            process.communicate(timeout=10)
