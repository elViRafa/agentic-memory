"""P1.3 direct reads, explicit retries, and pack budget contracts."""

from __future__ import annotations

import asyncio
import json

import pytest
from test_mcp_contract import error_text, mcp_session, structured

from memory_fabric import server
from memory_fabric.cli import main
from memory_fabric.diary import analyze_diary, approve, build_pack
from memory_fabric.diary.consent import diary_dir, invalidate_cache
from memory_fabric.paths import local_memory_dir, memory_store_dir
from memory_fabric.storage import (
    context_for_task,
    delete_memory_store,
    initialize_memory_fabric,
    keyword_search,
    read_memory_store,
    write_memory_store,
)
from memory_fabric.storage._read_recovery import MissingStoreRead
from memory_fabric.storage._shared import estimate_tokens
from memory_fabric.storage.failures import write_failure_memory

QUERY = "ORBITAL_BEACON_417"
KEY = "topic/deploy"
MISS = "topic/deploys"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_FABRIC_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "0")
    monkeypatch.setenv("MEMORY_FABRIC_FILE_SHARE_CAP", "0.25")
    cwd = str((tmp_path / "project").resolve())
    initialize_memory_fabric(cwd, memory_prompt="Mandatory rule. " * 240)
    write_memory_store(cwd, KEY, f"{QUERY} local guidance. " + "content " * 110)
    return cwd


def missing(cwd, path):
    with pytest.raises(MissingStoreRead) as caught:
        read_memory_store(cwd, path)
    assert isinstance(caught.value, FileNotFoundError)
    assert caught.value.code == "memory_store_not_found"
    return caught.value.suggestions


@pytest.mark.parametrize("indexed", [True, False])
def test_same_path_different_projects_round_trip(project, tmp_path, monkeypatch, indexed):
    if not indexed:
        monkeypatch.setattr("memory_fabric.storage.index.sync_index", lambda cwd: None)
        monkeypatch.setattr("shutil.which", lambda command: None)
    other = str((tmp_path / "linked").resolve())
    initialize_memory_fabric(other)
    write_memory_store(other, KEY, f"{QUERY} remote guidance")
    write_memory_store(other, "remote/deploys", "Only available in the linked project.")
    (local_memory_dir(project) / "config.toml").write_text(
        'related_repos = ["../linked"]', encoding="utf-8"
    )
    assert missing(project, MISS) == [KEY]
    assert len(keyword_search(project, QUERY)) == 1
    hits = keyword_search(project, QUERY, include_related=True)
    pack = context_for_task(project, QUERY, include_related=True, max_tokens=4000)
    assert len(hits) == len(pack["store_references"]) == 2
    for cwd, prefix, marker in ((project, "", "local"), (other, "[related:linked] ", "remote")):
        hit = next(hit for hit in hits if hit["section"] == prefix + "store:" + KEY)
        args = {k: hit[k] for k in ("cwd", "store_path")}
        assert args == {"cwd": cwd, "store_path": KEY}
        assert marker in read_memory_store(**args)["text"]
        label = prefix + "store/" + KEY
        assert label in pack["included_sections"]
        assert pack["store_references"][label] == args
        assert marker in read_memory_store(**pack["store_references"][label])["text"]
    with pytest.raises(ValueError):
        read_memory_store(project, "remote/deploys", retry_from=MISS)


@pytest.mark.parametrize("label", ["store:", "store/"])
def test_labels_are_hints_only_and_writes_stay_literal(project, label):
    legacy = label + KEY
    assert missing(project, legacy) == [KEY]
    assert read_memory_store(project, KEY, retry_from=legacy)["store_path"] == KEY
    if label == "store:":
        with pytest.raises(ValueError):
            write_memory_store(project, legacy, "Wrong note")
    else:
        write_memory_store(project, legacy, "Literal store prefix.")
        assert "Literal store prefix" in read_memory_store(project, legacy)["text"]
        with pytest.raises(ValueError, match="still exists"):
            read_memory_store(project, KEY, retry_from=legacy)
    assert "local guidance" in read_memory_store(project, KEY)["text"]


def test_deleted_renamed_unknown_ambiguous_and_superseded(project):
    delete_memory_store(project, KEY)
    assert missing(project, KEY) == []
    write_memory_store(project, "new/deploy", "Renamed note.")
    assert missing(project, KEY) == ["new/deploy"]
    for key in ("z/deploy", "a/deploy", "b/deployment", "topic/deploy-v2"):
        write_memory_store(project, key, "Other possible note.")
    assert missing(project, "topic/unrelated") == []
    assert missing(project, KEY) == ["a/deploy", "new/deploy", "z/deploy"]
    assert "Renamed" in read_memory_store(project, "new/deploy", retry_from=KEY)["text"]
    with pytest.raises(ValueError, match="suggestion"):
        read_memory_store(project, "b/deployment", retry_from=KEY)
    write_memory_store(project, "new/replacement", "Updated note.", supersedes=["new/deploy"])
    old = read_memory_store(project, "new/deploy")
    assert old["store_path"] == "new/deploy" and "Renamed" in old["text"]
    assert "new/replacement" in old["text"] and old["warnings"]
    assert "new/deploy" not in missing(project, KEY)
    with pytest.raises(ValueError):
        read_memory_store(project, "new/deploy", retry_from=KEY)


def test_rank_by_name_then_folder_and_exclude_broken_or_irrelevant(project):
    for key in ("zzz/deploy", "aaa/deploy", "topic/unrelated", "aaa/deploys", "aaa/deployz"):
        write_memory_store(project, key, "Potential match.")
    write_memory_store(project, "bad/deploys", "---\nreview_status: broken-evidence\n---\nBroken.")
    assert missing(project, MISS) == ["aaa/deploys", KEY, "aaa/deploy"]
    delete_memory_store(project, "aaa/deploys")
    with pytest.raises(ValueError, match="suggestion"):
        read_memory_store(project, "aaa/deploys", retry_from=MISS)


@pytest.mark.parametrize(
    "path",
    [
        "../topic/deploy",
        "store/../deploy",
        "store:../deploy",
        "topic/../../secret",
        r"..\deploy",
        "repo:other/topic/deploy",
        "[related:other] store:topic/deploy",
        "/topic/deploy",
        "topic//deploy",
        "topic/deploy\n",
        "a/b/c/d/e/f",
    ],
)
def test_invalid_read_cannot_trigger_suggestions(project, path):
    with pytest.raises(ValueError):
        read_memory_store(project, path)
    with pytest.raises(ValueError):
        read_memory_store(project, KEY, retry_from=path)
    with pytest.raises(ValueError):
        write_memory_store(project, path, "Never replace an existing note.")
    assert "local guidance" in read_memory_store(project, KEY)["text"]


def link_directory(link, target):
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        # Windows without symlink privileges still supports directory junctions.
        import os
        import subprocess

        if os.name != "nt":
            raise
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True)


def test_explicitly_linked_memory_root_still_supports_round_trips(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_FABRIC_HOME", str(tmp_path / "home"))
    cwd = str((tmp_path / "workspace").resolve())
    root = local_memory_dir(cwd)
    root.parent.mkdir()
    backing = tmp_path / "backing"
    backing.mkdir()
    link_directory(root, backing)
    write_memory_store(cwd, KEY, "LINKED_ROOT_293 explicitly mounted store.")
    assert missing(cwd, MISS) == [KEY]
    assert "LINKED_ROOT_293" in read_memory_store(cwd, KEY, retry_from=MISS)["text"]
    hits = keyword_search(cwd, "LINKED_ROOT_293")
    hit = next(hit for hit in hits if hit["section"] == "store:" + KEY)
    assert hit["cwd"] == cwd
    bundle = context_for_task(cwd, "LINKED_ROOT_293")
    assert bundle["store_references"]["store/" + KEY] == {"cwd": cwd, "store_path": KEY}


def test_linked_directory_cannot_redirect_operations(project, tmp_path):
    remote = str(tmp_path / "elsewhere")
    write_memory_store(remote, "notes/route", "Private LINK_ONLY_543")
    link_directory(memory_store_dir(project) / "escape", memory_store_dir(remote) / "notes")
    with pytest.raises(ValueError):
        read_memory_store(project, "escape/route")
    with pytest.raises(ValueError):
        write_memory_store(project, "escape/route", "Redirected.")
    with pytest.raises(ValueError):
        delete_memory_store(project, "escape/route")
    assert missing(project, "notes/route") == []
    assert keyword_search(project, "LINK_ONLY_543") == []
    assert context_for_task(project, "LINK_ONLY_543")["retrieval_status"] == "no_match"
    assert "Private" in read_memory_store(remote, "notes/route")["text"]


@pytest.mark.parametrize("budget", [700, 900, 4000])
def test_budget_or_miss_and_round_trip(project, budget):
    empty = context_for_task(project, "UNKNOWN_ZEBRA_99", max_tokens=budget)
    assert empty["retrieval_status"] == "no_match"
    assert empty.get("suggested_retry_budget") is None
    pack = context_for_task(project, QUERY, max_tokens=budget)
    cost = estimate_tokens(empty["text"])
    assert empty["mandatory_steering_tokens"] == pack["mandatory_steering_tokens"] == cost
    assert 900 < cost < 4000
    if budget < cost:
        assert pack["retrieval_status"] == "budget_limited"
        assert pack["estimated_tokens"] == cost and not pack["pack_stats"]["budget_fit"]
        assert not pack["store_references"]
        assert pack["text"] == empty["text"]
        assert pack["suggested_retry_budget"] > cost
        pack = context_for_task(project, QUERY, max_tokens=pack["suggested_retry_budget"])
    assert pack["retrieval_status"] == "matched"
    assert pack["estimated_tokens"] <= pack["token_budget"]
    assert QUERY in pack["text"]
    assert pack.get("suggested_retry_budget") is None
    assert pack["store_references"]["store/" + KEY]["store_path"] == KEY


@pytest.mark.parametrize("cap", ["0.001", "0.25", "1"])
def test_fitting_steering_can_still_omit_eligible_passage(project, monkeypatch, cap):
    monkeypatch.setenv("MEMORY_FABRIC_FILE_SHARE_CAP", cap)
    write_memory_store(project, KEY, f"{QUERY} retry excerpt. " + "long " * 2500, mode="replace")
    steering = context_for_task(project, "")["estimated_tokens"]
    limited = context_for_task(project, QUERY, max_tokens=steering + 1)
    assert limited["pack_stats"]["budget_fit"]
    assert limited["retrieval_status"] == "budget_limited"
    retry = context_for_task(project, QUERY, max_tokens=limited["suggested_retry_budget"])
    assert QUERY in retry["text"]
    assert retry["estimated_tokens"] <= retry["token_budget"]


def test_maximum_depth_and_secret_redaction(project):
    key = "one/two/three/four/endpoint"
    secret = "sk-abcdefghijklmnopqrstuvwxyz1234567890"
    written = write_memory_store(project, key, f"DEEP_NOTE_934 OPENAI_API_KEY={secret}")
    assert written["redactions"] > 0
    pack = context_for_task(project, "DEEP_NOTE_934")
    args = pack["store_references"]["store/" + key]
    assert args["store_path"] == key and secret not in pack["text"]
    for label in ("store/" + key, "store:" + key):
        assert missing(project, label) == [key]
        recovered = read_memory_store(**args, retry_from=label)
        assert secret not in recovered["text"] and "[REDACTED_SECRET]" in recovered["text"]


@pytest.mark.parametrize("metadata", ["review_status: stale", "superseded_by: notes/moved"])
def test_retry_keeps_historical_leads_labeled(project, metadata):
    # Writing fresh content clears stale, so apply lifecycle metadata separately.
    write_memory_store(project, "notes/previous", "HISTORY_NOTE_18")
    write_memory_store(project, "notes/previous", f"---\n{metadata}\n---\n", mode="append")
    query = "HISTORY_NOTE_18"
    limited = context_for_task(project, query, max_tokens=700)
    assert limited["retrieval_status"] == "budget_limited"
    result = context_for_task(project, query, max_tokens=limited["suggested_retry_budget"])
    assert result["retrieval_status"] == "historical_only"
    assert "Historical lead" in result["text"]
    assert not result.get("suggested_retry_budget")
    assert "notes/previous" not in missing(project, "old/previous")


def test_file_only_retry_and_broken_evidence(project):
    write_memory_store(project, "decisions/reader", "Use offset 17.", evidence=["src/reader.py"])
    write_memory_store(
        project, "notes/bad", "---\nreview_status: broken-evidence\n---\nBROKEN_NOTE_55"
    )
    miss = context_for_task(project, "BROKEN_NOTE_55", max_tokens=700)
    assert miss["retrieval_status"] == "no_match"
    assert miss.get("suggested_retry_budget") is None
    args = {"cwd": project, "query": "", "files_open": ["src/reader.py"]}
    limited = context_for_task(**args, max_tokens=900)
    matched = context_for_task(**args, max_tokens=limited["suggested_retry_budget"])
    assert matched["retrieval_status"] == "matched" and "Use offset 17." in matched["text"]
    assert matched["estimated_tokens"] <= matched["token_budget"]


def test_cli_contract(project, capsys):
    base = ["--cwd", project]
    for as_json in (True, False):
        args = base + (["--json"] if as_json else [])
        assert main([*args, "store", "read", MISS]) == 1
        output = capsys.readouterr()
        if as_json:
            failure = json.loads(output.out)
            assert failure["code"] == "memory_store_not_found"
            assert failure["suggestions"] == [KEY] and failure["retry_from"] == MISS
        else:
            assert (
                "not found" in output.err and f"store read {KEY} --retry-from {MISS}" in output.err
            )
        assert main([*args, "store", "read", KEY, "--retry-from", MISS]) == 0
        assert "local guidance" in capsys.readouterr().out
        assert main([*args, "query", QUERY]) == 0
        assert KEY in capsys.readouterr().out
        assert main([*args, "retrieve", QUERY, "--max-tokens", "700"]) == 0
        text = capsys.readouterr().out
        assert "budget_limited" in text and "suggested_retry_budget" in text
    assert main([*base, "store", "read", KEY, "--retry-from", "unknown"]) == 1


@pytest.mark.skipif(server.mcp is None, reason="optional MCP SDK unavailable")
def test_wire_round_trips_and_explicit_selection(project):
    async def exercise():
        async with mcp_session() as client:
            args = {"cwd": project, "query": QUERY}
            hits = structured(await client.call_tool("keyword_search_tool", args))["result"]
            hit = next(hit for hit in hits if hit["section"] == "store:" + KEY)
            direct = {key: hit[key] for key in ("cwd", "store_path")}
            read = "read_memory_store_tool"
            assert QUERY in structured(await client.call_tool(read, direct))["text"]
            task = "context_for_task_tool"
            limited = structured(await client.call_tool(task, {**args, "max_tokens": 900}))
            retry = {**args, "max_tokens": limited["suggested_retry_budget"]}
            packed = structured(await client.call_tool(task, retry))
            ref = packed["store_references"]["store/" + KEY]
            assert ref == direct
            assert QUERY in structured(await client.call_tool(read, ref))["text"]
            msg = error_text(await client.call_tool(read, {"cwd": project, "store_path": MISS}))
            payload = json.loads(msg[msg.index("{") :])
            assert payload["code"] == "memory_store_not_found"
            assert payload["suggestions"] == [KEY]
            selected = {**direct, "retry_from": payload["retry_from"]}
            assert QUERY in structured(await client.call_tool(read, selected))["text"]
            assert "suggestion" in error_text(
                await client.call_tool(read, {**direct, "retry_from": "unknown"})
            )

    asyncio.run(exercise())


@pytest.mark.parametrize("level", ["counts", "counts+queries"])
def test_private_counts_and_export(project, tmp_path, monkeypatch, level):
    monkeypatch.delenv("MEMORY_FABRIC_DIARY", raising=False)
    invalidate_cache()
    try:
        approve(level, confirmed=True)
        assert missing(project, MISS) == [KEY]
        read_memory_store(project, KEY)
        read_memory_store(project, KEY, retry_from=MISS)
        with pytest.raises(ValueError):
            read_memory_store(project, KEY, retry_from="unrelated")
        context_for_task(project, QUERY, max_tokens=700)
        context_for_task(project, "SENSITIVE_LOOKUP_543", max_tokens=700)
        write_failure_memory(project, "Synthetic missing index", "Regenerate the index")
        packed = tmp_path / "packed"
        build_pack(out=packed)
        for folder in (diary_dir(), packed):
            data = "".join(p.read_text(encoding="utf8") for p in folder.glob("*.jsonl"))
            assert all(
                value not in data
                for value in (KEY, QUERY, "SENSITIVE_LOOKUP_543", json.dumps(project)[1:-1])
            )
            counts = analyze_diary(diary=folder)["rollup"]["signals"]["retrieval_counts"]
            assert counts == {
                "read_n": 4,
                "failed_read_n": 2,
                "missing_read_n": 1,
                "recovered_read_n": 1,
                "budget_limited_n": 1,
                "no_match_n": 1,
            }
    finally:
        invalidate_cache()


def test_hardlinked_note_is_not_local_evidence(project, tmp_path):
    other = str(tmp_path / "other")
    write_memory_store(other, "topic/remote", "REMOTE_GUIDANCE_173")
    alias = memory_store_dir(project) / "topic/remote.md"
    alias.hardlink_to(memory_store_dir(other) / "topic/remote.md")
    with pytest.raises(ValueError, match="link"):
        read_memory_store(project, "topic/remote")
    with pytest.raises(ValueError, match="link"):
        write_memory_store(project, "topic/remote", "replacement")
    assert missing(project, "topic/remotes") == []
    assert not keyword_search(project, "REMOTE_GUIDANCE_173")
    assert context_for_task(project, "REMOTE_GUIDANCE_173")["retrieval_status"] == "no_match"
