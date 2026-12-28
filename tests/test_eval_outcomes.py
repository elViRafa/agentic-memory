"""Synthetic equivalents of the December field audit. All data lives under tmp_path."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

from memory_fabric.eval import evaluate_memory_fabric
from memory_fabric.frontmatter import dump_frontmatter, parse_frontmatter
from memory_fabric.storage import initialize_memory_fabric
from memory_fabric.storage.maps import regenerate_maps


def seed(root, count, high=0, refs=()):
    initialize_memory_fabric(str(root))
    memory = root / ".ai-memory"
    for name in ("framework-rules", "ubiquitous-language"):
        path = memory / f"{name}.md"
        meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        meta["summary"] = f"Project {name} for verifying shipments in the warehouse."
        path.write_text(
            dump_frontmatter(
                meta,
                f"# {name}\n"
                + (
                    "Warehouse transfers require a signed manifest before the loading dock opens. "
                    "The dispatcher records the carrier identifier and validates crate quantities. "
                ),
            ),
            encoding="utf-8",
        )
    folder = memory / "memory-store" / "architecture"
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(count):
        meta = dict(
            store_path=f"architecture/dock{i}",
            title=f"Dock {i}",
            summary=f"Manifest validation for warehouse dock number {i}.",
            tags=["shipping"],
            priority="high" if i < high else "medium",
            schema_version="1.3",
            last_updated="2026-12-23T10:00:00+00:00",
        )
        if not i and refs:
            meta["evidence"] = list(refs)
        body = f"Carrier manifest shipment{i} requires a signed receipt at warehouse dock {i}."
        (folder / f"dock{i}.md").write_text(dump_frontmatter(meta, body), encoding="utf-8")
    regenerate_maps(memory)


def fixtures(root, cases):
    path = root / ".ai-memory" / "evals" / "retrieval.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(cases), encoding="utf-8")


def evaluate(root, **kwargs):
    return asyncio.run(evaluate_memory_fabric(str(root), save_report=False, **kwargs))


def cli(root, *flags):
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from memory_fabric.cli import main; raise SystemExit(main())",
            "--cwd",
            str(root),
            *flags,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


@pytest.mark.parametrize(
    "refs, expected",
    [
        ([], (0, 0, 0, 0)),
        (["repo:unknown/src/main.py"], (0, 0, 1, 0)),
        (["issue:42", "https://example.org"], (0, 0, 2, 0)),
        (["ok.txt"], (1, 0, 0, 0)),
        (["ok.txt", "repo:unknown/a.py", "gone.kt", "lost.js", "commit:abc"], (1, 2, 1, 1)),
    ],
)
def test_reference_counts(tmp_path, monkeypatch, refs, expected):
    seed(tmp_path, 1, refs=refs)
    (tmp_path / "ok.txt").touch()

    def unavailable(*args, **kwargs):
        raise OSError("Git unavailable")

    monkeypatch.setattr("memory_fabric.storage.verify.subprocess.run", unavailable)
    result = evaluate(tmp_path)
    ids = {x["id"] for c in result["categories"] for x in c["checks"]}
    assert ("evidence_all_resolved" in ids) == (refs == ["ok.txt"])
    coverage = result["coverage"]["evidence"]
    assert tuple(coverage[k] for k in ("resolved", "broken", "skipped", "untested")) == expected
    if expected[2]:
        assert "evidence_skipped" in {x["id"] for x in result["advisories"]}


@pytest.mark.parametrize(
    "high,strict,status,reason",
    [
        (31, False, "pass", "priority_inflation"),
        (31, True, "fail", "priority_inflation"),
        (0, False, "fail", "store/architecture/dock0_evidence_broken"),
        (0, True, "fail", "store/architecture/dock0_evidence_broken"),
    ],
)
def test_field_snapshots(tmp_path, high, strict, status, reason):
    seed(tmp_path, 149 if high else 47, high, [] if high else ["gone.kt"])
    if high:
        fixtures(
            tmp_path,
            [
                dict(query=f"shipment{i}", expected_store_paths=[f"architecture/dock{i}"])
                for i in range(5)
            ],
        )
    args = ["eval", "--no-save"]
    if strict:
        args.append("--strict-priority-count")
    raw = cli(tmp_path, "--json", *args)
    console = cli(tmp_path, *args)
    assert raw.returncode == console.returncode == int(status == "fail"), raw.stderr
    data = json.loads(raw.stdout)
    assert (data["status"], data["score"]) == (status, 100)
    assert [x["id"] for x in data["blocking_reasons"]] == ([reason] if status == "fail" else [])
    assert [x["id"] for x in data["advisories"]] == (
        ([] if strict else [reason]) if high else ["retrieval_fixtures_absent"]
    )
    assert data["coverage"]["retrieval"] == {
        "status": "pass" if high else "untested",
        "passed": 5 if high else 0,
        "failed": 0,
    }
    assert (
        console.stdout.index("status: " + status)
        < console.stdout.index(reason)
        < console.stdout.index("score: 100")
    )
    assert console.stdout.splitlines()[:2] == [
        f"status: {status}",
        (
            ("blocker" if strict else "advisory")
            + " [priority_inflation]: 31/149 store files are priority=high (count >= 24)."
        )
        if high
        else "blocker [store/architecture/dock0_evidence_broken]: "
        "store/architecture/dock0 cites evidence that no longer resolves: file not found: gone.kt",
    ]
    if not high:
        assert "untested" in console.stdout and "gone.kt" in console.stdout


def test_critical_findings_survive_growth(tmp_path):
    for n in (1, 501):
        seed(tmp_path, n, refs=["gone.kt"])
        fixtures(
            tmp_path,
            [
                {"query": "missingdock", "expected_store_paths": ["architecture/missing"]},
                {"query": "missingdock", "must_include_store_path": "architecture/missing"},
            ],
        )
        result = evaluate(tmp_path)
        assert result["status"] == "fail"
        assert {x["id"] for x in result["blocking_reasons"]} == {
            "store/architecture/dock0_evidence_broken",
            "retrieval_case_0",
            "retrieval_pack_case_1",
        }
        assert result["coverage"]["retrieval"]["failed"] == 2


def test_no_usable_fixtures(tmp_path):
    seed(tmp_path, 50)
    for cases in ([], [{"query": "no assertions", "use_pack": True}]):
        fixtures(tmp_path, cases)
        result = evaluate(tmp_path)
        assert result["coverage"]["retrieval"]["status"] == "untested"
        assert result["status"] == "pass"
        assert result["advisories"]


def test_mcp_matches_cli(tmp_path):
    pytest.importorskip("mcp")
    from test_mcp_contract import mcp_session, structured

    seed(tmp_path, 49, 24)

    async def check():
        async with mcp_session() as session:
            for strict in (False, True):
                args = {"cwd": str(tmp_path)}
                flags = ["--json", "eval", "--no-save"]
                if strict:
                    args["strict_priority_count"] = True
                    flags.append("--strict-priority-count")
                wire = structured(await session.call_tool("evaluate_memory_fabric_tool", args))
                output = json.loads(cli(tmp_path, *flags).stdout)
                assert wire["status"] == ("fail" if strict else "pass")
                for key in ("score", "status", "coverage", "blocking_reasons", "advisories"):
                    assert wire[key] == output[key]

    asyncio.run(check())


def test_no_dilution_at_warning_score():
    from memory_fabric.eval._shared import _category, _check, _memory_result

    for check_id in ("retrieval_case_0", "retrieval_pack_case_0", "x_evidence_broken"):
        checks = [_check(check_id, "fail", "high", "Required check failed", "Fix it")]
        checks.extend(_check(str(i), "pass", "info", "OK", "") for i in range(3))
        result = _memory_result(
            generated_at="",
            cwd=Path.cwd(),
            memory_dir=Path.cwd(),
            categories=[_category("test", 1, checks)],
            report_paths=[],
            warnings=[],
            llm_notes=[],
        )
        assert result["score"] == 75
        assert result["status"] == "fail"
        assert result["blocking_reasons"] == checks[:1]


def test_saved_report(tmp_path):
    seed(tmp_path, 2, refs=["missing.kt"])
    result = asyncio.run(evaluate_memory_fabric(str(tmp_path)))
    saved, markdown = map(Path, result["report_paths"][:2])
    assert json.loads(saved.read_text(encoding="utf-8")) == result
    text = markdown.read_text(encoding="utf-8")
    assert text.index("status: fail") < text.index("missing.kt") < text.index("score:")
    assert "retrieval: untested" in text


@pytest.mark.parametrize(
    "total,high,strict,expected",
    [
        (7, 7, True, None),
        (8, 3, False, None),
        (8, 4, False, "blocking_reasons"),
        (49, 23, True, None),
        (49, 24, False, "advisories"),
        (49, 24, True, "blocking_reasons"),
        (48, 24, False, "blocking_reasons"),
    ],
)
def test_priority_thresholds(tmp_path, total, high, strict, expected):
    seed(tmp_path, total, high)
    result = evaluate(tmp_path, strict_priority_count=strict)
    locations = [
        field
        for field in ("blocking_reasons", "advisories")
        for check in result[field]
        if check["id"] == "priority_inflation"
    ]
    assert locations == ([] if expected is None else [expected])
    assert result["status"] == ("fail" if expected == "blocking_reasons" else "pass")


@pytest.mark.parametrize(
    "second,advisory",
    [
        ("repo:unknown/file.py", "evidence_skipped"),
        ("ok.txt:99", "evidence_stale_lines"),
        ("commit:abcd", "evidence_untested"),
    ],
)
def test_valid_reference_cannot_mask_incomplete_verification(
    tmp_path, monkeypatch, second, advisory
):
    seed(tmp_path, 2, refs=["ok.txt", second])
    (tmp_path / "ok.txt").write_text("receipt", encoding="utf-8")

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("git", 5)

    monkeypatch.setattr("memory_fabric.storage.verify._check_commit_ref", timeout)
    result = evaluate(tmp_path, strict_priority_count=True)
    assert result["status"] == "pass"
    assert result["blocking_reasons"] == []
    assert advisory in {c["id"] for c in result["advisories"]}
    assert "evidence_all_resolved" not in {
        c["id"] for category in result["categories"] for c in category["checks"]
    }
    assert sum(result["coverage"]["evidence"].values()) == 2


def test_single_required_miss_blocks_among_passing_fixtures(tmp_path):
    seed(tmp_path, 5)
    cases = [
        {"query": f"shipment{i}", "expected_store_paths": [f"architecture/dock{i}"]}
        for i in range(5)
    ]
    cases.append({"query": "missingdock", "must_include_store_path": "architecture/missing"})
    fixtures(tmp_path, cases)
    raw = cli(tmp_path, "--json", "eval", "--no-save")
    result = json.loads(raw.stdout)
    assert raw.returncode == 1
    assert result["status"] == "fail"
    assert result["coverage"]["retrieval"] == {"status": "fail", "passed": 5, "failed": 1}
    assert [c["id"] for c in result["blocking_reasons"]] == ["retrieval_pack_case_5"]


def test_unverified_citation_preserves_broken_marker_until_rechecked(tmp_path):
    from memory_fabric.storage import verify_evidence

    seed(tmp_path, 1, refs=["gone.kt"])
    key = "store/architecture/dock0"
    assert verify_evidence(str(tmp_path))["marked_broken"] == [key]
    note = tmp_path / ".ai-memory" / "memory-store" / "architecture" / "dock0.md"
    meta, body = parse_frontmatter(note.read_text(encoding="utf-8"))
    meta["evidence"] = ["repo:unknown/gone.kt"]
    note.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    original = note.read_bytes()
    assert verify_evidence(str(tmp_path))["cleared"] == []
    assert note.read_bytes() == original
    meta["evidence"] = ["restored.kt"]
    (tmp_path / "restored.kt").touch()
    note.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    assert verify_evidence(str(tmp_path))["cleared"] == [key]
