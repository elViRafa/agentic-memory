import asyncio
import json
from pathlib import Path

import pytest
from test_mcp_contract import mcp_session, structured

from memory_fabric import server
from memory_fabric.cli import main
from memory_fabric.storage import context_for_task, initialize_memory_fabric, keyword_search
from memory_fabric.storage.global_memory import read_global_memory
from memory_fabric.storage.store import write_memory_store
from memory_fabric.storage.verify import verify_evidence

_QUERY = "bradesco mobile notification relay"


@pytest.fixture
def workspaces(tmp_path: Path) -> tuple[str, Path]:
    caller = tmp_path / "notification-droid"
    target = tmp_path / "Controle-gastos"
    caller.mkdir()
    target.mkdir()
    initialize_memory_fabric(str(caller))
    initialize_memory_fabric(str(target))
    (target / "contract.md").write_text("Generic v1\n", encoding="utf-8")
    write_memory_store(
        str(target),
        "decisions/mobile-notification-relay",
        "Bradesco mobile notification relay. Generic v1 payload covers Pix alerts.",
    )
    return str(caller), target


def _configure(cwd: str, text: str) -> None:
    (Path(cwd) / ".ai-memory" / "config.toml").write_text(text, encoding="utf-8")


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_opt_in_read_only_recall(workspaces: tuple[str, Path], capsys) -> None:
    cwd, target = workspaces
    original = _snapshot(target)
    _configure(cwd, 'related_repos = ["../Controle-gastos"]')
    assert keyword_search(cwd, _QUERY) == []
    assert context_for_task(cwd, _QUERY)["retrieval_status"] == "no_match"
    assert main(["--cwd", cwd, "--json", "query", _QUERY, "--include-related"]) == 0
    hits = json.loads(capsys.readouterr().out)
    assert (
        hits[0]["section"] == "[related:Controle-gastos] store:decisions/mobile-notification-relay"
    )
    assert main(["--cwd", cwd, "--json", "retrieve", _QUERY, "--include-related"]) == 0
    pack = json.loads(capsys.readouterr().out)
    assert (
        "[related:Controle-gastos] store/decisions/mobile-notification-relay"
        in pack["included_sections"]
    )
    assert "Generic v1 payload" in pack["text"]
    assert pack["retrieval_status"] == "matched"
    assert pack["estimated_tokens"] <= pack["token_budget"]
    assert _snapshot(target) == original


def test_related_evidence_and_moved_repos(workspaces: tuple[str, Path]) -> None:
    cwd, target = workspaces
    write_memory_store(
        cwd,
        "decisions/relay",
        "Use the shared webhook contract.",
        evidence=[
            "repo:finance/contract.md:1",
            "repo:finance/contract.md:8",
            "repo:finance/missing.md",
            "repo:finance/../escape.md",
            "repo:unknown/anything",
        ],
    )
    assert len(verify_evidence(cwd, mark_broken=False)["skipped"]) == 5
    _configure(cwd, '[related_repos]\nfinance = "../Controle-gastos"')
    result = verify_evidence(cwd, mark_broken=False)
    assert len(result["broken"][0]["problems"]) == 2
    assert len(result["stale_lines"][0]["problems"]) == 1
    assert [ref["ref"] for ref in result["skipped"]] == ["repo:unknown/anything"]
    target.rename(target.with_name("moved"))
    result = verify_evidence(cwd, mark_broken=False)
    assert result["ok"] and len(result["skipped"]) == 5
    assert any("unavailable" in warning for warning in result["warnings"])


def test_duplicate_names_and_aliases(workspaces: tuple[str, Path]) -> None:
    cwd, _target = workspaces
    another = Path(cwd).parent / "archive" / "Controle-gastos"
    another.mkdir(parents=True)
    initialize_memory_fabric(str(another))
    _configure(cwd, 'related_repos = ["../Controle-gastos", "../archive/Controle-gastos"]')
    pack = context_for_task(cwd, _QUERY, include_related=True)
    assert pack["retrieval_status"] == "no_match"
    assert any("ambiguous" in warning for warning in pack["warnings"])
    _configure(
        cwd,
        '[related_repos]\nfinance="../Controle-gastos"\n'
        'duplicate="../Controle-gastos"\narchive="../archive/Controle-gastos"',
    )
    hits = keyword_search(cwd, _QUERY, include_related=True)
    assert len(hits) == 1 and hits[0]["section"].startswith("[related:finance]")


def test_global_init_creates_tier_zero_once(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("MEMORY_FABRIC_HOME", str(tmp_path / "global-home"))
    assert read_global_memory()["warnings"]
    assert main(["--cwd", str(tmp_path), "global", "init", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["created"] is True
    original = read_global_memory()
    assert "Global Directives" in original["text"]
    assert main(["--cwd", str(tmp_path), "--json", "global", "init"]) == 0
    assert json.loads(capsys.readouterr().out)["created"] is False
    assert read_global_memory() == original
    assert context_for_task(str(tmp_path), "hello")["included_sections"][0] == "global/directives"


@pytest.mark.skipif(server.mcp is None, reason="optional SDK unavailable")
def test_related_recall_mcp_contract(workspaces: tuple[str, Path]) -> None:
    cwd, _ = workspaces
    _configure(cwd, '[related_repos]\nfinance="../Controle-gastos"')

    async def exercise() -> None:
        async with mcp_session() as client:
            args = {"cwd": cwd, "query": _QUERY, "include_related": True}
            results = structured(await client.call_tool("keyword_search_tool", args))["result"]
            assert results[0]["section"].startswith("[related:finance]")
            pack = structured(await client.call_tool("context_for_task_tool", args))
            assert pack["retrieval_status"] == "matched"
            assert "[related:finance]" in pack["text"]

    asyncio.run(exercise())
