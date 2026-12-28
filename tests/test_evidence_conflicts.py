"""Regression checks for review ownership and guidance after verification."""

import asyncio
import shutil

import pytest

from memory_fabric import server
from memory_fabric.storage.semantic import set_embedder
from memory_fabric.storage.verify import verify_evidence

pytestmark = pytest.mark.skipif(server.mcp is None, reason="requires MCP SDK")
KEY = "notes/signal"
CLAIM = "zircon beacon"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "0")
    monkeypatch.setenv("MEMORY_FABRIC_SEMANTIC", "0")
    return str(tmp_path)


def note(project, status, key=KEY):
    server.write_memory_store_tool(
        project, key, f"---\nreview_status: {status}\n---\n{CLAIM}", evidence="absent.py"
    )


def assert_withheld(project):
    assert not server.keyword_search_tool(project, CLAIM)
    pack = server.context_for_task_tool(project, CLAIM)
    assert CLAIM not in pack["text"]
    assert pack["retrieval_status"] == "no_match"
    assert CLAIM not in server.read_combined_context_tool(project, query=CLAIM)["text"]


@pytest.mark.parametrize("status", ["current", "pending", "promoted", "dropped", "custom"])
def test_verification_respects_explicit_review(project, tmp_path, monkeypatch, status):
    note(project, status)
    assert server.keyword_search_tool(project, CLAIM)
    assert verify_evidence(project, mark_broken=False)["broken"]
    assert server.keyword_search_tool(project, CLAIM)
    verify_evidence(project)
    assert_withheld(project)
    direct = server.read_memory_store_tool(project, KEY)
    assert direct["metadata"]["review_status"] == status
    assert "Closed (broken-evidence)." in direct["text"]
    assert not verify_evidence(project)["marked_broken"]
    server.write_memory_store_tool(project, KEY, CLAIM, evidence="repo:other/test")
    assert verify_evidence(project)["coverage"]["skipped"] == 1
    assert_withheld(project)
    with monkeypatch.context() as mp:
        mp.setattr("memory_fabric.storage.index.sync_index", lambda cwd: None)
        assert_withheld(project)
        mp.setattr(shutil, "which", lambda *args: None)
        assert_withheld(project)
    server.write_memory_store_tool(project, KEY, CLAIM, evidence="absent.py")
    (tmp_path / "absent.py").touch()
    assert_withheld(project)
    assert verify_evidence(project)["cleared"] == ["store/" + KEY]
    assert server.read_memory_store_tool(project, KEY)["metadata"]["review_status"] == status
    assert server.keyword_search_tool(project, CLAIM)


@pytest.mark.parametrize("field", ["absent.py", "false", '[""]', "[true]", '[" ", ""]'])
def test_malformed_evidence_cannot_clear_exclusion(project, field):
    note(project, "broken-evidence")
    server.write_memory_store_tool(project, KEY, f"---\nevidence: {field}\n---\n{CLAIM}")
    result = verify_evidence(project)
    assert result["coverage"]["untested"] >= 1
    assert not result["cleared"]
    assert_withheld(project)
    server.write_memory_store_tool(project, KEY, CLAIM)
    assert_withheld(project)


def test_explicit_withdrawal_preserves_owner(project):
    note(project, "pending")
    verify_evidence(project)
    server.write_memory_store_tool(project, KEY, "---\nevidence: []\n---\nRevised.")
    meta = server.read_memory_store_tool(project, KEY)["metadata"]
    assert meta["review_status"] == "pending"
    assert meta["evidence"] == []
    assert "evidence_status" not in meta


def test_blank_delimiters_are_not_withdrawal(project):
    note(project, "broken-evidence")
    with pytest.raises(ValueError):
        server.write_memory_store_tool(project, KEY, CLAIM, evidence=" , ")
    assert_withheld(project)


def test_conflict_semantic_and_suggestions(project, monkeypatch):
    note(project, "promoted")
    verify_evidence(project)
    monkeypatch.setenv("MEMORY_FABRIC_SEMANTIC", "1")
    set_embedder(lambda rows: [[1.0, 0.0] for _ in rows])
    try:
        assert not server.keyword_search_tool(project, "distant meadow")
        with pytest.raises(FileNotFoundError) as miss:
            server.read_memory_store_tool(project, "notes/signals")
        assert not miss.value.suggestions
    finally:
        set_embedder(None)


def test_generated_views_between_verify_and_rebuild(project, monkeypatch):
    key = "architecture/signal"
    server.write_memory_store_tool(
        project, key, f"---\nsummary: {CLAIM}\n---\n{CLAIM}", title=CLAIM, evidence="absent.py"
    )
    asyncio.run(server.dream_tool(project, apply=True))
    assert CLAIM in server.read_combined_context_tool(project)["text"].lower()
    assert verify_evidence(project)["marked_broken"]
    for apply in (None, False, True, True):
        if apply is not None:
            asyncio.run(server.dream_tool(project, apply=apply))
        for mode in ("maps", "full"):
            monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", mode)
            for q in (None, CLAIM):
                a = server.read_combined_context_tool(project, max_tokens=10000, query=q)
                assert CLAIM not in a["text"].lower()
        assert not server.keyword_search_tool(project, CLAIM)
        assert CLAIM in server.read_memory_store_tool(project, key)["text"]
    assert "broken-evidence" in server.read_memory_store_tool(project, "index")["text"]


def test_mixed_pack_labels_and_missing_successor(project):
    for slug, metadata in (
        ("live", "priority: high"),
        ("past", "superseded_by: notes/missing"),
        ("retired", "superseded_by: notes/live"),
    ):
        server.write_memory_store_tool(
            project, "notes/" + slug, f"---\n{metadata}\n---\n{CLAIM} {slug} claim"
        )
    a = server.context_for_task_tool(project, CLAIM)
    assert a["retrieval_status"] == "matched"
    assert "live claim" in a["text"]
    assert "past claim" not in a["text"] and "retired claim" not in a["text"]
    assert "Historical lead (closed)" in a["text"]
    assert "notes/missing" in a["text"]


def test_steering_keeps_warning_without_failed_summary(project, monkeypatch):
    section = "framework-rules"
    server.write_local_memory_tool(
        project,
        section,
        f"---\nsummary: {CLAIM}\nevidence: [absent.py]\nreview_status: current\n---\n{CLAIM} must remain a required directive.",
        mode="replace",
    )
    verify_evidence(project)
    for dream in (False, True):
        if dream:
            asyncio.run(server.dream_tool(project, apply=True))
        monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", "full")
        for a in (
            server.context_for_task_tool(project, CLAIM, max_tokens=10),
            server.read_combined_context_tool(project, max_tokens=10000),
        ):
            assert "local/" + section in a["included_sections"]
            assert "broken-evidence" in a["text"]
            assert CLAIM not in a["text"]


def test_broken_source_cannot_be_promoted_or_reopened_by_drop(project):
    note(project, "pending")
    verify_evidence(project)
    with pytest.raises(ValueError, match="broken"):
        server.promote_review_tool(project, KEY, "notes/approved")
    server.drop_review_tool(project, KEY)
    assert_withheld(project)
    assert server.read_memory_store_tool(project, KEY)["metadata"]["review_status"] == "dropped"


def test_promotion_cannot_reopen_broken_destination(project):
    note(project, "broken-evidence")
    server.write_memory_store_tool(
        project, "notes/draft", "---\nreview_status: pending\n---\nRevised."
    )
    with pytest.raises(ValueError, match="broken"):
        server.promote_review_tool(project, "notes/draft", KEY)
    assert_withheld(project)
    assert CLAIM in server.read_memory_store_tool(project, KEY)["text"]


def test_closed_source_stays_closed_in_compiled_startup(project, monkeypatch):
    monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", "full")
    server.write_memory_store_tool(project, KEY, "---\nsuperseded_by: notes/missing\n---\n" + CLAIM)
    asyncio.run(server.dream_tool(project, apply=True))
    a = server.read_combined_context_tool(project, max_tokens=10000)
    assert CLAIM not in a["text"]


@pytest.mark.parametrize("status", ["current", "pending", "promoted", "stale-line"])
def test_direct_read_does_not_invent_closure(project, status):
    note(project, status)
    a = server.read_memory_store_tool(project, KEY)
    assert "Closed (" not in a["text"]


def test_stale_review_survives_broken_verification_and_dream(project):
    note(project, "current")
    server.write_memory_store_tool(project, KEY, "---\nreview_status: stale\n---\n", mode="append")
    assert server.read_memory_store_tool(project, KEY)["metadata"]["review_status"] == "stale"
    verify_evidence(project)
    for apply in (False, True, True):
        asyncio.run(server.dream_tool(project, apply=apply))
        direct = server.read_memory_store_tool(project, KEY)
        assert direct["metadata"]["review_status"] == "stale"
        assert direct["metadata"]["evidence_status"] == "broken-evidence"
        assert_withheld(project)


def test_mixed_history_is_never_the_current_answer(project):
    note(project, "current")
    server.write_memory_store_tool(project, KEY, "---\nreview_status: stale\n---\n", mode="append")
    server.write_memory_store_tool(project, "notes/live", CLAIM + " accepted")
    a = server.context_for_task_tool(project, CLAIM)
    assert a["retrieval_status"] == "matched"
    assert "Historical lead (stale)" in a["text"]
    assert len(a["store_references"]) == 2


def test_broken_end_of_chain_then_repair(project, tmp_path):
    note(project, "pending")
    for old, link in (("origin", "bridge"), ("bridge", "signal")):
        server.write_memory_store_tool(
            project,
            "notes/" + old,
            f"---\nsuperseded_by: notes/{link}\n---\nobsidian bridge old claim",
        )
    verify_evidence(project)
    for fixed in (False, True):
        if fixed:
            (tmp_path / "absent.py").touch()
            verify_evidence(project)
        hits = server.keyword_search_tool(project, "obsidian bridge")
        a = server.context_for_task_tool(project, "obsidian bridge")
        assert ("store/" + KEY in a["store_references"]) == fixed
        assert any(h["store_path"] == KEY for h in hits) == fixed
        assert "old claim" not in a["text"]
        assert a["retrieval_status"] == ("matched" if fixed else "historical_only")


@pytest.mark.parametrize("mode", ["maps", "full"])
def test_no_unlabelled_stale_guidance_at_startup(project, monkeypatch, mode):
    monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", mode)
    server.write_memory_store_tool(project, KEY, CLAIM, title=CLAIM)
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "1")
    server.write_memory_store_tool(project, KEY, "---\nreview_status: stale\n---\n", mode="append")
    assert server.read_memory_store_tool(project, KEY)["metadata"]["review_status"] == "stale"
    a = server.read_combined_context_tool(project, max_tokens=10000)
    assert CLAIM not in a["text"].lower()
    assert "Historical lead (stale)" in server.context_for_task_tool(project, CLAIM)["text"]
