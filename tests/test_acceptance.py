"""Upgrade and interrupted verification on isolated, synthetic stores."""

import asyncio
import os
from pathlib import Path

import pytest

from memory_fabric.frontmatter import dump_frontmatter, parse_frontmatter
from memory_fabric.storage import (
    context_for_task,
    dream,
    index,
    keyword_search,
    maps,
    read_combined_context,
    read_memory_store,
    review,
    verify_evidence,
    write_local_memory,
    write_memory_store,
)
from memory_fabric.storage.digest import render_viewer

CLAIM = "cobalt sandpiper"
KEY = "architecture/flight"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "0")
    monkeypatch.setenv("MEMORY_FABRIC_SEMANTIC", "0")
    return str(tmp_path)


def seed(project, fields="", evidence=None, key=KEY):
    write_memory_store(
        project,
        key,
        f"---\nsummary: {CLAIM}\n{fields}\n---\n{CLAIM}",
        title=CLAIM,
        evidence=evidence,
    )


@pytest.mark.parametrize(
    "status",
    ["review_status: broken-evidence", "review_status: pending\nevidence_status: broken-evidence"],
)
def test_missing_citations_are_not_withdrawal(project, status):
    seed(project, status)
    result = verify_evidence(project)
    assert not result["cleared"]
    assert result["coverage"]["untested"]
    write_memory_store(project, KEY, CLAIM)
    assert not keyword_search(project, CLAIM)
    write_memory_store(project, KEY, CLAIM, evidence=[])
    assert keyword_search(project, CLAIM)


def test_old_mark_still_invalidates_stale_copies(project, monkeypatch):
    seed(project, "review_status: pending", ["gone.py"])
    asyncio.run(dream(project, apply=True))
    assert CLAIM in read_combined_context(project)["text"]
    # Simulate a process exiting between writing the source and invalidating maps.
    with monkeypatch.context() as mp:
        mp.setattr("memory_fabric.storage.verify._invalidate_views", lambda *args: None)
        verify_evidence(project)
    verify_evidence(project)
    assert CLAIM not in read_combined_context(project)["text"]
    assert CLAIM not in render_viewer(project)
    asyncio.run(dream(project, apply=True, ignore_cooldown=True))
    assert "Broken evidence" in read_combined_context(project)["text"]
    verify_evidence(project)
    assert "Broken evidence" in read_combined_context(project)["text"]


@pytest.mark.parametrize("auto", [False, True])
def test_preserve_edits_without_republishing_an_invalidated_map(tmp_path, auto):
    root = tmp_path / "vault"
    store = root / "memory-store" / "architecture"
    store.mkdir(parents=True)
    src = store / "flight.md"
    meta = {"title": CLAIM, "evidence": ["gone.py"]}
    src.write_text(dump_frontmatter(meta, CLAIM), encoding="utf8")
    maps.regenerate_maps(root)
    path = root / "architecture.md"
    with path.open("a", encoding="utf8") as stream:
        stream.write("\nManual edit must survive.\n")
    verify_evidence(str(tmp_path), memory_dir=root)
    assert "Manual edit" in path.read_text(encoding="utf8")
    if auto:
        maps.regenerate_category_map(root, "architecture")
    maps.regenerate_maps(root)
    maps.regenerate_maps(root)
    texts = [parse_frontmatter(p.read_text(encoding="utf8")) for p in root.rglob("*.md")]
    assert any("Manual edit" in body for _, body in texts)
    for header, body in texts:
        if not header.get("evidence_pending_rebuild") and not header.get("review_status"):
            assert CLAIM not in body


@pytest.mark.parametrize(
    "field", ["superseded_by: notes/missing", "closed_at: 2025-01-01", "review_status: dropped"]
)
def test_no_promotion_into_retired_target(project, field):
    seed(project, field)
    seed(project, "review_status: pending", key="notes/draft")
    before = read_memory_store(project, KEY)["text"]
    with pytest.raises(ValueError):
        review.promote_review(project, "notes/draft", KEY)
    assert read_memory_store(project, KEY)["text"] == before


def test_promoted_claim_keeps_its_citations(project):
    seed(project, "review_status: pending", ["gone.py"], key="notes/draft")
    review.promote_review(project, "notes/draft", KEY)
    verify_evidence(project)
    assert not keyword_search(project, CLAIM)


@pytest.mark.parametrize("indexed", [True, False])
def test_closed_without_successor_is_not_current(project, monkeypatch, indexed):
    seed(project, "closed_at: 2026-01-01", key="decisions/flight")
    if not indexed:
        monkeypatch.setattr(index, "sync_index", lambda _: None)
    assert context_for_task(project, CLAIM)["retrieval_status"] != "matched"
    assert all(CLAIM not in hit["snippet"] for hit in keyword_search(project, CLAIM))
    assert CLAIM not in read_combined_context(project, query=CLAIM)["text"]
    asyncio.run(dream(project, apply=True))
    for mode in ("maps", "full"):
        monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", mode)
        assert CLAIM not in read_combined_context(project, max_tokens=10000)["text"]


def test_disabled_directive_does_not_reappear_in_index(project):
    write_local_memory(
        project,
        "framework-rules",
        f"---\ncontext: false\nsummary: {CLAIM}\n---\n# {CLAIM}\nSecret wording.",
        mode="replace",
    )
    asyncio.run(dream(project, apply=True))
    assert CLAIM not in read_combined_context(project)["text"]


def test_metadata_only_directive_update(project):
    write_local_memory(
        project,
        "framework-rules",
        CLAIM + " always check flight instruments before takeoff.",
        mode="replace",
    )
    assert CLAIM in context_for_task(project, CLAIM)["text"]
    write_local_memory(project, "framework-rules", "---\ncontext: false\n---\n", mode="append")
    assert CLAIM not in context_for_task(project, CLAIM)["text"]


def test_cached_legacy_directive_respects_live_routing(tmp_path, monkeypatch):
    from memory_fabric.storage import context

    root = tmp_path / "vault"
    root.mkdir()
    monkeypatch.setattr(context, "local_memory_dir", lambda cwd: root)
    monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", "full")
    (root / "framework-rules.md").write_text(
        dump_frontmatter({"section": "framework-rules", "context": False}, CLAIM)
    )
    (root / "consolidated_memory.md").write_text(
        "<!-- memory-fabric:local/framework-rules -->\n" + CLAIM
    )
    bundle = read_combined_context(str(tmp_path))
    assert CLAIM not in bundle["text"]


def test_partial_view_write_is_recoverable(tmp_path, monkeypatch):
    root = tmp_path / "vault"
    store = root / "memory-store" / "architecture"
    store.mkdir(parents=True)
    (store / "flight.md").write_text(
        dump_frontmatter({"title": CLAIM, "evidence": ["gone.py"]}, CLAIM)
    )
    maps.regenerate_maps(root)
    path = root / "architecture.md"
    before = path.read_bytes()
    original = Path.replace

    def fail(source, target):
        if target == path:
            raise PermissionError("simulated sharing violation")
        return original(source, target)

    with monkeypatch.context() as mp:
        mp.setattr(Path, "replace", fail)
        result = verify_evidence(str(tmp_path), memory_dir=root)
        assert not result["ok"] and any("Unable to invalidate" in w for w in result["warnings"])
        assert path.read_bytes() == before
    verify_evidence(str(tmp_path), memory_dir=root)
    assert parse_frontmatter(path.read_text(encoding="utf8"))[0]["evidence_pending_rebuild"]


def test_hard_linked_map_is_not_overwritten(tmp_path):
    root = tmp_path / "vault"
    store = root / "memory-store" / "architecture"
    store.mkdir(parents=True)
    (store / "flight.md").write_text(dump_frontmatter({"title": CLAIM}, CLAIM))
    maps.regenerate_maps(root)
    path = root / "architecture.md"
    outside = tmp_path / "outside.md"
    outside.hardlink_to(path)
    before = outside.read_bytes()
    (store / "flight.md").write_text(dump_frontmatter({"title": "New"}, CLAIM))
    maps.regenerate_category_map(root, "architecture")
    assert outside.read_bytes() == before


def test_preserve_index_on_replacement_with_hard_link(tmp_path, monkeypatch):
    root = tmp_path / "vault"
    root.mkdir()
    monkeypatch.setattr(index, "local_memory_dir", lambda _: root)
    note = root / "note.md"
    note.write_text(dump_frontmatter({"title": "ok"}, "Safe"))
    other = tmp_path / "other.md"
    other.write_text(dump_frontmatter({"title": "outside"}, CLAIM))
    walk = index._file_mtimes

    def swap(root):
        yield from walk(root)
        note.unlink()
        note.hardlink_to(other)

    monkeypatch.setattr(index, "_file_mtimes", swap)
    conn = index.sync_index(str(tmp_path))
    try:
        assert conn is None or not index.load_rows(conn, root)
    finally:
        index.close_quietly(conn)


def test_existing_marker_with_mixed_and_partial_checks(project, tmp_path):
    (tmp_path / "good.py").touch()
    seed(project, "review_status: pending", ["good.py", "gone.py", "repo:unknown/file"])
    assert verify_evidence(project)["coverage"] == dict(resolved=1, broken=1, skipped=1, untested=0)
    write_memory_store(project, KEY, CLAIM, evidence=["good.py", "repo:unknown/file"])
    assert not verify_evidence(project)["cleared"]
    assert not keyword_search(project, CLAIM)
    write_memory_store(project, KEY, CLAIM, evidence=["good.py"])
    assert verify_evidence(project)["cleared"]
    assert read_memory_store(project, KEY)["metadata"]["review_status"] == "pending"


def test_map_never_replaces_custom_steering(project):
    write_local_memory(
        project,
        "flight",
        "---\nrole: steering\ncontext: true\n---\nAlways inspect instruments before each takeoff.",
        mode="replace",
    )
    seed(project, key="flight/takeoff")
    asyncio.run(dream(project, apply=True))
    assert "local/flight" in context_for_task(project, "", max_tokens=10)["included_sections"]


def test_incomplete_walk_is_never_a_complete_verification_or_index(project, tmp_path, monkeypatch):
    (tmp_path / "ok.py").touch()
    seed(project, evidence=["ok.py"])
    seed(project, evidence=["absent.py"], key="notes/unseen")
    conn = index.sync_index(project)
    assert conn is not None
    index.close_quietly(conn)
    real = os.scandir

    def deny(path):
        if isinstance(path, (str, Path)) and Path(path).name == "notes":
            raise PermissionError("unavailable subtree")
        return real(path)

    with monkeypatch.context() as mp:
        mp.setattr(os, "scandir", deny)
        report = verify_evidence(project, mark_broken=False)
        assert report["unreadable_files"] and report["warnings"]
        assert index.sync_index(project) is None
    assert verify_evidence(project, mark_broken=False)["broken"]


@pytest.mark.skipif(os.name != "nt", reason="case-insensitive Windows names")
def test_reserved_names_are_case_insensitive(tmp_path):
    from memory_fabric.storage._shared import _searchable_paths

    for name in (
        "Consolidated_Memory.MD",
        "REVIEWS.md",
        "PRIVATE/notes.md",
        "a/SnapShots/notes.md",
    ):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump_frontmatter({"generated": True}, CLAIM), encoding="utf8")
    assert not list(_searchable_paths(tmp_path))


def test_ignored_subtree_not_reintroduced_via_successor_or_map(project):
    seed(project, key="architecture/private/hidden")
    write_memory_store(
        project, "notes/old", "---\nsuperseded_by: architecture/private/hidden\n---\nMarble wren"
    )
    assert all(CLAIM not in h["snippet"] for h in keyword_search(project, "Marble wren"))
    asyncio.run(dream(project, apply=True))
    assert CLAIM not in read_combined_context(project)["text"]


def test_close_proposal_requires_eligible_successor(project):
    seed(project, key="notes/old")
    seed(project, "review_status: broken-evidence", key="notes/retired")
    seed(
        project,
        "review_status: pending\nclose_candidate: notes/old\nclose_successor: notes/retired",
        key="notes/draft",
    )
    with pytest.raises(ValueError, match="broken"):
        review.promote_review(project, "notes/draft", "")
    assert "superseded_by" not in read_memory_store(project, "notes/old")["metadata"]


def test_unsafe_flat_section_remains_untouched(tmp_path, monkeypatch):
    from memory_fabric.storage import sections

    other = tmp_path / "other.md"
    other.write_text(dump_frontmatter({"role": "steering"}, "Original."))
    alias = tmp_path / "linked.md"
    alias.hardlink_to(other)
    monkeypatch.setattr(sections, "_section_path", lambda *a: alias)
    with pytest.raises(ValueError, match="link"):
        write_local_memory(str(tmp_path), "framework-rules", "Forbidden.", mode="replace")
    assert "Forbidden" not in other.read_text()


def test_stale_cached_note_cannot_return_after_deletion(tmp_path, monkeypatch):
    from memory_fabric.storage import context

    root = tmp_path / "vault"
    root.mkdir()
    monkeypatch.setattr(context, "local_memory_dir", lambda cwd: root)
    monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", "full")
    (root / "consolidated_memory.md").write_text(
        "<!-- memory-fabric:store/notes/deleted -->\n" + CLAIM
    )
    assert CLAIM not in read_combined_context(str(tmp_path))["text"]


def test_write_and_drop_dont_discard_exclusion(project):
    seed(project, "review_status: pending", ["lost.py"])
    verify_evidence(project)
    review.drop_review(project, KEY)
    write_memory_store(project, KEY, CLAIM)
    verify_evidence(project)
    meta = read_memory_store(project, KEY)["metadata"]
    assert (meta["evidence_status"], meta["review_status"]) == ("broken-evidence", "dropped")
    assert not keyword_search(project, CLAIM)


def test_v6_index_migrates_to_v7_and_reprojects_broken_evidence_status(project):
    import sqlite3

    from memory_fabric.paths import local_memory_dir

    seed(project, "review_status: pending\nevidence_status: broken-evidence", ["lost.py"])
    seed(project, "closed_at: 2026-01-01", key="decisions/closed-flight")
    conn = index.sync_index(project)
    assert conn is not None
    index.close_quietly(conn)

    db_path = index.index_db_path(local_memory_dir(project))
    raw_conn = sqlite3.connect(str(db_path))
    try:
        with raw_conn:
            raw_conn.execute(
                "UPDATE files SET review_status = 'pending' WHERE store_path = ?", (KEY,)
            )
            raw_conn.execute(
                "UPDATE files SET review_status = '' WHERE store_path = ?",
                ("decisions/closed-flight",),
            )
            raw_conn.execute("UPDATE meta SET value = '6' WHERE key = 'schema_version'")
    finally:
        raw_conn.close()

    hits = keyword_search(project, CLAIM)
    assert all(CLAIM not in hit["snippet"] for hit in hits)
    assert all(hit["store_path"] != KEY for hit in hits)
    assert context_for_task(project, CLAIM)["retrieval_status"] != "matched"

    raw_conn = sqlite3.connect(str(db_path))
    try:
        version = raw_conn.execute(
            "SELECT value FROM meta WHERE key = 'schema_version'"
        ).fetchone()[0]
        assert version == "7"
        rows = {
            row[0]: (row[1], row[2])
            for row in raw_conn.execute(
                "SELECT store_path, review_status, rank_body_offset FROM files"
            )
        }
        assert rows[KEY][0] == "broken-evidence"
        assert rows[KEY][1] is not None
        assert rows["decisions/closed-flight"][0] == "closed-without-successor"
        assert rows["decisions/closed-flight"][1] is not None
    finally:
        raw_conn.close()


def test_v6_index_migration_preserves_cached_embeddings(project):
    import sqlite3
    import struct

    from memory_fabric.paths import local_memory_dir

    seed(project, key=KEY)
    conn = index.sync_index(project)
    assert conn is not None
    relpath, digest = conn.execute("SELECT relpath, content_hash FROM files").fetchone()
    index.close_quietly(conn)

    db_path = index.index_db_path(local_memory_dir(project))
    raw_conn = sqlite3.connect(str(db_path))
    try:
        with raw_conn:
            raw_conn.execute(
                "INSERT INTO embeddings (path, model, content_hash, dim, vector) "
                "VALUES (?, ?, ?, ?, ?)",
                (relpath, "fixture-v6", digest, 2, struct.pack("<2f", 1.0, 0.0)),
            )
            raw_conn.execute("UPDATE meta SET value = '6' WHERE key = 'schema_version'")
    finally:
        raw_conn.close()

    conn = index.sync_index(project)
    assert conn is not None
    try:
        assert (
            conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == "7"
        )
        assert conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0] == 1
        assert conn.execute("SELECT rank_body_offset FROM files").fetchone()[0] is not None
    finally:
        index.close_quietly(conn)


def test_v6_index_migration_resumes_after_interrupted_sync(project, monkeypatch):
    import sqlite3

    from memory_fabric.paths import local_memory_dir

    seed(project, "review_status: pending\nevidence_status: broken-evidence", ["lost.py"])
    conn = index.sync_index(project)
    assert conn is not None
    index.close_quietly(conn)

    db_path = index.index_db_path(local_memory_dir(project))
    raw_conn = sqlite3.connect(str(db_path))
    try:
        with raw_conn:
            raw_conn.execute(
                "UPDATE files SET review_status = 'pending' WHERE store_path = ?", (KEY,)
            )
            raw_conn.execute("UPDATE meta SET value = '6' WHERE key = 'schema_version'")
    finally:
        raw_conn.close()

    def fail_walk(_memory_dir):
        raise OSError("simulated permission failure")

    with monkeypatch.context() as mp:
        mp.setattr(index, "_file_mtimes", fail_walk)
        assert index.sync_index(project) is None

    raw_conn = sqlite3.connect(str(db_path))
    try:
        assert (
            raw_conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0]
            == "7"
        )
        assert (
            raw_conn.execute(
                "SELECT rank_body_offset FROM files WHERE store_path = ?", (KEY,)
            ).fetchone()[0]
            is None
        )
    finally:
        raw_conn.close()

    conn = index.sync_index(project)
    assert conn is not None
    try:
        status, offset = conn.execute(
            "SELECT review_status, rank_body_offset FROM files WHERE store_path = ?", (KEY,)
        ).fetchone()
        assert status == "broken-evidence"
        assert offset is not None
    finally:
        index.close_quietly(conn)


def test_invalidate_view_handles_eof_frontmatter_and_malformed_delimiter(tmp_path, monkeypatch):
    from memory_fabric.storage import verify

    root = tmp_path / "vault"
    store = root / "memory-store" / "architecture"
    store.mkdir(parents=True)
    src = store / "flight.md"
    src.write_text(dump_frontmatter({"title": CLAIM, "evidence": ["gone.py"]}, CLAIM), "utf-8")

    # Generated view whose closing frontmatter delimiter sits at EOF with no trailing newline.
    # parse_frontmatter rejects it with FrontmatterError; verify_evidence must degrade safely.
    view = root / "architecture.md"
    view.write_text("---\ngenerated: true\n---", encoding="utf-8")

    result = verify_evidence(str(tmp_path), memory_dir=root)
    assert not result["ok"]
    assert any("Unable to invalidate architecture.md" in w for w in result["warnings"])

    # Direct _invalidate_views path when frontmatter metadata parses as generated
    # but raw content ends at "\n---" (no trailing newline).
    real_parse = verify.parse_frontmatter

    def parse_eof_stub(text):
        if text == "---\ngenerated: true\n---":
            return {"generated": True}, ""
        if "no closing delimiter" in text:
            return {"generated": True}, ""
        return real_parse(text)

    monkeypatch.setattr(verify, "parse_frontmatter", parse_eof_stub)
    eof_warnings: list[str] = []
    eof_failed = verify._invalidate_views(
        root, ["store/architecture/flight"], eof_warnings, {"store/architecture/flight": src}
    )
    assert eof_failed is False
    meta, _ = real_parse(view.read_text(encoding="utf-8"))
    assert meta["evidence_pending_rebuild"] is True

    # Malformed raw view lacking closing frontmatter delimiter degrades safely without ValueError.
    broken_view = root / "broken.md"
    broken_view.write_text("---\ngenerated: true\nno closing delimiter", encoding="utf-8")
    warnings: list[str] = []
    failed = verify._invalidate_views(
        root, ["store/broken/item"], warnings, {"store/broken/item": src}
    )
    assert failed is True
    assert any("Unable to invalidate broken.md" in w for w in warnings)
