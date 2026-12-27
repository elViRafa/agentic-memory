"""Regression coverage for Phase 3 review and handoff lifecycle changes."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

from memory_fabric.cli import main
from memory_fabric.eval.memory_quality import _evaluate_section_coverage
from memory_fabric.frontmatter import dump_frontmatter, parse_frontmatter
from memory_fabric.hook_runner import session_start_context
from memory_fabric.paths import local_memory_dir, memory_store_dir
from memory_fabric.storage import (
    context_for_task,
    doctor,
    dream,
    initialize_memory_fabric,
    keyword_search,
    read_combined_context,
    read_memory_store,
    write_memory_store,
)
from memory_fabric.storage._doctor_environment import _check_install_drift
from memory_fabric.storage.contradictions import Contradiction, detect_contradictions
from memory_fabric.storage.review import (
    drop_review,
    list_pending_reviews,
    migrate_legacy_reviews,
    promote_review,
    queue_contradiction_reviews,
    queue_prose_superseded_reviews,
)


@pytest.fixture
def project(tmp_path: Path) -> str:
    cwd = str(tmp_path)
    initialize_memory_fabric(cwd)
    return cwd


def _metadata(cwd: str, path: str) -> dict:
    return read_memory_store(cwd, path)["metadata"]


def test_doctor_distinguishes_copied_launcher_from_install_drift(tmp_path: Path) -> None:
    launcher = tmp_path / "shims" / "ai-memory.exe"
    installed = tmp_path / "venv" / "Scripts" / launcher.name
    launcher.parent.mkdir()
    installed.parent.mkdir(parents=True)
    installed.write_bytes(b"installed launcher")
    launcher.write_bytes(installed.read_bytes())
    with (
        patch("shutil.which", return_value=str(launcher)),
        patch("sys.executable", str(installed.with_name("python.exe"))),
    ):
        warnings: list[str] = []
        _check_install_drift(str(tmp_path), warnings)
        assert warnings == []
        prior = launcher.stat()
        launcher.write_bytes(b"different launcher")
        os.utime(launcher, ns=(prior.st_atime_ns, prior.st_mtime_ns))
        _check_install_drift(str(tmp_path), warnings)
        assert any("different installation" in warning for warning in warnings)


def test_doctor_distinguishes_decision_from_run_instructions(project: str) -> None:
    write_memory_store(
        project,
        "pretraining/run-receipt",
        "# Run receipt\n\nDo not use this receipt as the current adapter pointer.",
    )
    write_memory_store(
        project,
        "fine-tuning/output-policy",
        "# Decision: preserve raw output\n\nKeep an unmodified copy for replay.",
    )
    warnings = doctor(project)["warnings"]
    placement = [warning for warning in warnings if "ADR under a diary prefix" in warning]
    assert len(placement) == 1
    assert "fine-tuning/output-policy.md" in placement[0]


def test_metadata_only_append_keeps_stale_review_status(project: str) -> None:
    path = "fine-tuning/receipt"
    write_memory_store(project, path, "The prior run used the fallback checkpoint.")
    stored = memory_store_dir(project) / f"{path}.md"
    metadata, body = parse_frontmatter(stored.read_text(encoding="utf-8"))
    metadata["review_status"] = "stale"
    stored.write_text(dump_frontmatter(metadata, body), encoding="utf-8")

    write_memory_store(project, path, "", priority="low", mode="append")

    updated, persisted_body = parse_frontmatter(stored.read_text(encoding="utf-8"))
    assert updated["review_status"] == "stale"
    assert updated["priority"] == "low"
    assert persisted_body == body


def _legacy_review(cwd: str, name: str, *, candidate: str, successor: str) -> Path:
    path = memory_store_dir(cwd) / "reviews" / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        dump_frontmatter(
            {
                "title": "Fixture review",
                "priority": "low",
                "review_status": "pending",
                "contradiction_kind": "numeric",
                "close_candidate": candidate,
                "close_successor": successor,
                "suggested_close_kind": "revision",
            },
            "reviewfeedbackneedle appears in this legacy advisory. The bypass limit is 900.",
        ),
        encoding="utf-8",
    )
    return path


def test_legacy_reviews_are_excluded_before_migration_and_keep_old_ids(project: str) -> None:
    a, b = "architecture/early", "architecture/later"
    write_memory_store(project, a, "The bypass limit is 200.")
    write_memory_store(project, b, "The bypass limit is 700.")
    first = _legacy_review(project, "first", candidate=a, successor=b)
    alias = _legacy_review(project, "second", candidate=b, successor=a)
    legacy_map = local_memory_dir(project) / "reviews.md"
    legacy_map.write_text(
        dump_frontmatter({"section": "reviews", "generated": True}, "reviewfeedbackneedle"),
        encoding="utf-8",
    )
    assert list_pending_reviews(project)["total"] == 1
    assert "1 review proposal(s) pending" in session_start_context(project)
    assert keyword_search(project, "reviewfeedbackneedle") == []
    assert not any(
        "reviews" in key
        for key in context_for_task(project, "reviewfeedbackneedle")["included_sections"]
    )
    assert all(
        not hit.store_path_a.startswith("reviews/") and not hit.store_path_b.startswith("reviews/")
        for hit in detect_contradictions(local_memory_dir(project))
    )

    with (
        patch("memory_fabric.storage.review._save_queue", side_effect=OSError("disk is full")),
        pytest.raises(OSError, match="disk is full"),
    ):
        migrate_legacy_reviews(project)
    assert first.exists() and alias.exists()

    result = asyncio.run(dream(project, mode="light", apply=True, ignore_cooldown=True))
    assert result["changed"]
    assert not first.exists() and not alias.exists()
    assert legacy_map.is_file()
    queue = local_memory_dir(project) / "evals" / "reviews.json"
    records = json.loads(queue.read_text(encoding="utf-8"))["records"]
    assert {"reviews/first", "reviews/second"} <= set(records)
    assert records["reviews/second"]["metadata"]["close_candidate"] == b
    before = queue.read_bytes()
    asyncio.run(dream(project, mode="light", apply=True, ignore_cooldown=True))
    assert queue.read_bytes() == before

    result = promote_review(project, "reviews/first", "")
    assert result["action"] == "promote-close"
    assert _metadata(project, a)["superseded_by"] == b
    assert not drop_review(project, "reviews/second")["changed"]
    assert list_pending_reviews(project)["total"] == 0


def test_preview_preserves_review_files_and_applied_dream_retires_generated_map(
    project: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = "architecture/early", "architecture/later"
    write_memory_store(project, a, "The transport has an older limit.")
    write_memory_store(project, b, "The transport now uses a higher limit.")
    legacy = _legacy_review(project, "old", candidate=a, successor=b)
    memory = local_memory_dir(project)
    body = "reviewfeedbackneedle"
    generated_meta = {
        "generated": True,
        "section": "reviews",
        "body_hash": hashlib.md5(body.encode()).hexdigest(),
    }
    generated_map = memory / "reviews.md"
    generated_map.write_text(dump_frontmatter(generated_meta, body), encoding="utf-8")
    (memory / "consolidated_memory.md").write_text(
        "<!-- memory-fabric:local/index -->\nA cached summary.\n"
        "<!-- memory-fabric:store/reviews/old -->\n" + body + "\n"
        "<!-- memory-fabric:local/reviews -->\n" + dump_frontmatter(generated_meta, body),
        encoding="utf-8",
    )
    monkeypatch.setenv("MEMORY_FABRIC_HOME", str(Path(project) / "isolated-home"))
    monkeypatch.setenv("MEMORY_FABRIC_STARTUP_MODE", "full")
    bundle = read_combined_context(project)
    # Even an incomplete legacy cache must retain both live steering sections.
    assert bundle["included_sections"] == [
        "local/framework-rules",
        "local/ubiquitous-language",
        "local/index",
    ]
    assert "A cached summary." in bundle["text"]
    assert body not in bundle["text"]
    coverage = _evaluate_section_coverage(memory, {})
    assert not any(check["id"].startswith("reviews_map_") for check in coverage["checks"])

    asyncio.run(dream(project, mode="light", apply=False))
    assert legacy.exists() and generated_map.exists()
    assert not (memory / "evals" / "reviews.json").exists()
    asyncio.run(dream(project, mode="light", apply=True, ignore_cooldown=True))
    assert not legacy.exists() and not generated_map.exists()
    assert main(["--cwd", project, "review", "--promote", "reviews/old"]) == 0
    assert _metadata(project, a)["superseded_by"] == b


def test_generated_review_queue_deduplicates_dropped_and_reversed_hits(project: str) -> None:
    first, second = "architecture/early", "architecture/later"
    hit = Contradiction(first, second, "numeric", "These limits conflict.", "")
    reverse = Contradiction(second, first, "numeric", "The same conflict.", "")
    (key,) = queue_contradiction_reviews(project, [hit, reverse])
    assert queue_contradiction_reviews(project, [reverse, hit]) == []
    assert list_pending_reviews(project)["entries"][0]["store_path"] == key
    assert drop_review(project, key)["changed"]
    assert queue_contradiction_reviews(project, [hit]) == []
    assert list_pending_reviews(project)["total"] == 0


def test_prose_and_passive_capture_promotion(project: str) -> None:
    write_memory_store(project, "architecture/earlier", "This maximum was superseded.")
    write_memory_store(project, "architecture/later", "The maximum is now 18.")
    (key,) = queue_prose_superseded_reviews(project)
    assert promote_review(project, key, "architecture/later")["action"] == "promote-close"
    assert _metadata(project, "architecture/earlier")["superseded_by"] == "architecture/later"
    capture = "episodic/commits/2026-12-04/abc"
    write_memory_store(
        project,
        capture,
        dump_frontmatter(
            {"review_status": "pending", "tags": ["passive-capture"]}, "Captured work."
        ),
    )
    assert promote_review(project, capture, "decisions/durable")["action"] == "promote"
    assert _metadata(project, "decisions/durable")["promoted_from"] == capture
    assert list_pending_reviews(project)["total"] == 0


def test_doctor_limits_resolved_and_mangled_checks_to_real_signals(project: str) -> None:
    for key, title, metadata in (
        ("decisions/se-o", "Seção", {}),
        ("decisions/gr-fico", "Gráfico", {}),
        ("decisions/importa-o", "Importação", {}),
        ("decisions/phase-d-audio-and-assets", "Phase D — Revised layout", {}),
        ("decisions/v2-phase-d-complete", "Phase D is complete", {"priority": "medium"}),
        ("episodic/2026-12-04", "Jornal episódico", {}),
        ("status/current-posture", "Live posture", {"priority": "high"}),
        ("status/custom-posture", "Live policy", {"role": "posture", "priority": "high"}),
        ("status/generated", "Generated", {"generated": True, "priority": "high"}),
        ("decisions/retired", "Retired", {"priority": "high"}),
    ):
        path = memory_store_dir(project) / f"{key}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            dump_frontmatter(
                {
                    "store_path": key,
                    "title": title,
                    "summary": "This issue was resolved.",
                    **metadata,
                },
                "This issue was resolved.",
            ),
            encoding="utf-8",
        )
    warnings = doctor(project)["warnings"]
    accents = [item for item in warnings if "accent-mangled" in item]
    assert len(accents) == 3
    assert all(any(slug in item for item in accents) for slug in ("se-o", "gr-fico", "importa-o"))
    resolved = [item for item in warnings if "body looks resolved" in item]
    assert len(resolved) == 1 and "retired.md" in resolved[0]


def _handoff(cwd: str, path: str, lane: str | None = None, **metadata):
    if lane is not None:
        metadata["lane"] = lane
    return write_memory_store(
        cwd,
        path,
        dump_frontmatter(metadata, "Continue checking the current integration."),
    )


def test_handoff_exact_scope_and_legacy_advisory(project: str) -> None:
    legacy = "fine-tuning/next-session-legacy"
    old, replacement = "fine-tuning/ot/next-session-old", "fine-tuning/ot/next-session-new"
    other_folder = "fine-tuning/rag/next-session-old"
    _handoff(project, legacy, priority="high")
    legacy_path = memory_store_dir(project) / f"{legacy}.md"
    metadata, body = parse_frontmatter(legacy_path.read_text(encoding="utf-8"))
    metadata.pop("lane")
    legacy_path.write_text(dump_frontmatter(metadata, body), encoding="utf-8")
    _handoff(project, other_folder)
    _handoff(project, old, priority="high")
    result = _handoff(project, replacement)
    assert any(legacy in item for item in result["warnings"])
    assert _metadata(project, old)["superseded_by"] == replacement
    assert _metadata(project, old)["priority"] == "low"
    assert _metadata(project, replacement)["role"] == "handoff"
    assert _metadata(project, replacement)["priority"] == "medium"
    assert "superseded_by" not in _metadata(project, legacy)
    assert "superseded_by" not in _metadata(project, other_folder)

    _handoff(project, "fine-tuning/track-a-handoff", "lane-a")
    _handoff(project, "fine-tuning/alt/track-b-handoff", "lane-b")
    _handoff(project, "pretraining/track-a-handoff", "lane-a")
    _handoff(project, "fine-tuning/alt/track-a-handoff", "lane-a")
    assert _metadata(project, "fine-tuning/track-a-handoff")["superseded_by"] == (
        "fine-tuning/alt/track-a-handoff"
    )
    assert "superseded_by" not in _metadata(project, "fine-tuning/alt/track-b-handoff")
    assert "superseded_by" not in _metadata(project, "pretraining/track-a-handoff")


def test_top_level_handoffs_share_a_default_lane_in_each_category(project: str) -> None:
    old = "fine-tuning/next-session-old"
    replacement = "fine-tuning/next-session-new"
    independent = "fine-tuning/export-handoff"
    other_category = "pretraining/next-session-current"
    _handoff(project, old)
    _handoff(project, independent, "export")
    _handoff(project, other_category)
    _handoff(project, replacement)
    _handoff(project, replacement)
    assert _metadata(project, old)["superseded_by"] == replacement
    assert _metadata(project, replacement)["lane"] == "default"
    for key in (replacement, independent, other_category):
        assert "superseded_by" not in _metadata(project, key)


def test_explicit_paths_take_precedence_and_keep_guards(project: str) -> None:
    outside = "pretraining/old-handoff"
    standing = "decisions/standing"
    peer = "fine-tuning/newer-handoff"
    slot = "fine-tuning/lane-b-handoff"
    _handoff(project, outside, valid_from="2026-08-01")
    _handoff(project, peer, lane="r", valid_from="2026-09-01")
    _handoff(project, slot, lane="target", valid_from="2026-07-01")
    write_memory_store(project, standing, "This is standing architecture policy.")
    writer = "fine-tuning/explicit-handoff"
    _handoff(
        project,
        writer,
        lane="target",
        valid_from="2026-08-20",
        supersedes=[outside, standing, peer],
    )
    assert _metadata(project, outside)["superseded_by"] == writer
    for path in (peer, standing, slot):
        assert "superseded_by" not in _metadata(project, path)
    _handoff(project, "pretraining/second-handoff", "separate", supersedes=[outside])
    assert _metadata(project, outside)["superseded_by"] == writer


def test_concurrent_handoffs_have_one_winner_in_the_slot(project: str) -> None:
    paths = [f"fine-tuning/next-session-{index}" for index in range(4)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_handoff, project, path) for path in paths]
        for future in futures:
            assert future.result()["changed"]
    active = [path for path in paths if "superseded_by" not in _metadata(project, path)]
    assert len(active) == 1
    for path in set(paths) - set(active):
        assert _metadata(project, path)["priority"] == "low"


def test_inherited_ephemeral_priority_is_normalized_on_write(project: str) -> None:
    for key in ("episodic/2026-11-01", "decisions/first-complete"):
        write_memory_store(project, key, "Old project progress.", priority="high")
        assert _metadata(project, key)["priority"] == "high"
        write_memory_store(project, key, "Old project progress with a correction.")
        assert _metadata(project, key)["priority"] == "medium"

    key = "episodic/current-posture"
    write_memory_store(
        project, key, dump_frontmatter({"role": "posture"}, "A live policy."), priority="high"
    )
    write_memory_store(project, key, "Previous issue resolved. Current dependency is live.")
    assert _metadata(project, key)["priority"] == "high"

    key = "architecture/api"
    write_memory_store(project, key, "A standing API invariant.", priority="high")
    write_memory_store(project, key, "An API invariant with a resolved implementation problem.")
    assert _metadata(project, key)["priority"] == "high"
