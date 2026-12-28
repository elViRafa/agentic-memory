import asyncio
from pathlib import Path

import pytest

from memory_fabric import server
from memory_fabric.frontmatter import parse_frontmatter
from memory_fabric.storage.semantic import set_embedder
from memory_fabric.storage.verify import verify_evidence

pytestmark = pytest.mark.skipif(server.mcp is None, reason="requires MCP SDK")


@pytest.mark.parametrize("backend", ["index", "python"])
def test_replace_preserves_broken_citations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "0")
    if backend == "python":
        monkeypatch.setattr("memory_fabric.storage.index.sync_index", lambda cwd: None)
        monkeypatch.setattr("shutil.which", lambda command: None)
    cwd = str(tmp_path)
    key = "architecture/relay"
    q = "quartz beacon"

    def delivered():
        hits = server.keyword_search_tool(cwd, q)
        pack = server.context_for_task_tool(cwd, q, max_tokens=900)
        return (
            any(h.get("store_path") == key for h in hits),
            "store/" + key in pack["store_references"],
        )

    server.write_memory_store_tool(cwd, key, q, evidence="absent.py")
    assert verify_evidence(cwd, mark_broken=False)["broken"]
    assert delivered() == (True, True)
    assert verify_evidence(cwd)["marked_broken"]
    assert delivered() == (False, False)
    read = server.read_memory_store_tool(cwd, key)
    _, body = parse_frontmatter(read["text"])
    assert body.lstrip().startswith("Closed (broken-evidence).")
    server.write_memory_store_tool(cwd, key, body + "\nEdited.")
    edited = server.read_memory_store_tool(cwd, key)
    assert edited["metadata"]["evidence"] == ["absent.py"]
    assert delivered() == (False, False)
    assert edited["metadata"]["review_status"] == "broken-evidence"
    server.write_memory_store_tool(
        cwd, key, "---\nreview_status: current\n---\n" + q, evidence="absent.py"
    )
    assert delivered() == (False, False)
    (tmp_path / "absent.py").touch()
    assert verify_evidence(cwd)["ok"]
    assert delivered() == (True, True)


def test_prose_is_not_a_lifecycle_marker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "0")
    monkeypatch.setenv("MEMORY_FABRIC_SEMANTIC", "1")
    cwd = str(tmp_path)
    server.write_memory_store_tool(cwd, "notes/plain", "Closed (broken-evidence).\n\nQuartz beacon")
    server.write_memory_store_tool(cwd, "notes/broken", "Quartz beacon", evidence="gone.py")
    verify_evidence(cwd)
    set_embedder(lambda texts: [[1.0, 0.0] for _ in texts])
    try:
        for query in ("quartz beacon", "unrelated airline"):
            assert [h["store_path"] for h in server.keyword_search_tool(cwd, query)] == [
                "notes/plain"
            ]
        assert not server.keyword_search_tool(cwd, "unknown_identifier")
        assert (
            server.context_for_task_tool(cwd, "unrelated airline")["retrieval_status"] == "no_match"
        )
    finally:
        set_embedder(None)


def test_dream_does_not_republish_broken_guidance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "1")
    cwd = str(tmp_path)
    key = "architecture/relay"
    text = "quartz beacon"
    server.write_memory_store_tool(
        cwd,
        key,
        "---\nsummary: quartz beacon\n---\n" + text,
        title=text,
        tags="quartz,beacon",
        evidence="missing.py",
    )
    assert verify_evidence(cwd)["marked_broken"]
    monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", "full")
    assert "store/" + key not in server.read_combined_context_tool(cwd)["included_sections"]
    asyncio.run(server.dream_tool(cwd, apply=True))
    assert server.read_memory_store_tool(cwd, key)["metadata"]["review_status"] == "broken-evidence"
    assert not server.keyword_search_tool(cwd, text)
    for mode in ("maps", "full"):
        monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", mode)
        for query in (None, text):
            pack = server.read_combined_context_tool(cwd, query=query, max_tokens=8000)
            assert text not in pack["text"].lower()
    assert "broken-evidence" in server.read_memory_store_tool(cwd, "index")["text"]
