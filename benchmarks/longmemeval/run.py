#!/usr/bin/env python3
"""Run the cleaned LongMemEval-S split through Memory Fabric's keyword search."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shlex
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import closing
from pathlib import Path
from statistics import mean
from typing import Any, TypedDict

ROOT = Path(__file__).resolve().parents[2]
DATASET_REVISION = "98d7416c24c778c2fee6e6f3006e7a073259d48f"
DATASET_SHA256 = "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
CASE_COUNT = 500
CUTOFFS = (5, 10)


class Turn(TypedDict):
    role: str
    content: str


class Case(TypedDict):
    question_id: str
    question_type: str
    question: str
    haystack_session_ids: list[str]
    haystack_dates: list[str]
    haystack_sessions: list[list[Turn]]
    answer_session_ids: list[str]


class Result(TypedDict):
    question_id: str
    question_type: str
    session_count: int
    ranked_session_ids: list[str]
    answer_session_ids: list[str]
    redactions: int
    excluded: str | None
    metrics: dict[str, float] | None


def load_dataset(path: Path) -> list[Case]:
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
        if digest != DATASET_SHA256:
            raise ValueError(f"{path}: SHA-256 {digest} does not match the pinned cleaned S split")
        handle.seek(0)
        cases: list[Case] = json.load(handle)
    ids = {case["question_id"] for case in cases}
    if len(cases) != CASE_COUNT or len(ids) != CASE_COUNT:
        raise ValueError(f"Expected {CASE_COUNT} distinct question IDs in the cleaned S split")
    return cases


def session_metrics(ranked: list[str], targets: set[str]) -> dict[str, float]:
    metrics = {}
    for k in CUTOFFS:
        top = ranked[:k]
        hits = targets.intersection(top)
        dcg = sum(1 / math.log2(rank + 2) for rank, item in enumerate(top) if item in targets)
        ideal = sum(1 / math.log2(rank + 2) for rank in range(min(k, len(targets))))
        metrics[f"recall_any@{k}"] = float(bool(hits))
        metrics[f"recall_all@{k}"] = float(hits == targets)
        metrics[f"ndcg_any@{k}"] = dcg / ideal
    return metrics


def retrieve(case: Case, cwd: str) -> tuple[list[str], int]:
    from memory_fabric.storage.index import sync_index
    from memory_fabric.storage.search import keyword_search
    from memory_fabric.storage.store import write_memory_store

    session_ids = case["haystack_session_ids"]
    sessions = zip(session_ids, case["haystack_dates"], case["haystack_sessions"], strict=True)
    session_by_path = {}
    redactions = 0
    for number, (session_id, timestamp, turns) in enumerate(sessions, start=1):
        lines = [f"Session date: {timestamp}"]
        for turn in turns:
            lines.extend(("", f"{turn['role']}:"))
            lines.extend(f"> {line}" for line in turn["content"].splitlines())
        written = write_memory_store(
            cwd,
            f"longmemeval/session-{number:04d}",
            "\n".join(lines),
            title="Conversation session",
            priority="medium",
        )
        session_by_path[written["path"]] = session_id
        redactions += written["redactions"]

    index = sync_index(cwd)
    if index is None:
        raise RuntimeError(f"Could not index the sessions for {case['question_id']}")
    # Duplicate corpus IDs can consume several ranked positions before de-duplication.
    limit = CUTOFFS[-1] if len(set(session_ids)) == len(session_ids) else len(session_ids)
    with closing(index):
        matches = keyword_search(cwd, case["question"], limit, semantic=False, _index=index)
    ranked = list(dict.fromkeys(session_by_path[match["path"]] for match in matches))
    return ranked[: CUTOFFS[-1]], redactions


def evaluate_case(case: Case, scratch: Path) -> Result:
    ids = case["haystack_session_ids"]
    targets = set(case["answer_session_ids"])
    if not targets.issubset(ids):
        raise ValueError(f"{case['question_id']}: evidence session ID missing from the history")
    with tempfile.TemporaryDirectory(dir=scratch) as cwd:
        ranked, redactions = retrieve(case, cwd)
    excluded = None
    if "_abs" in case["question_id"]:
        excluded = "abstention"
    elif not targets:
        excluded = "unlabeled"
    return {
        "question_id": case["question_id"],
        "question_type": case["question_type"],
        "session_count": len(ids),
        "ranked_session_ids": ranked,
        "answer_session_ids": sorted(targets),
        "redactions": redactions,
        "excluded": excluded,
        "metrics": session_metrics(ranked, targets) if excluded is None else None,
    }


def summarize(results: list[Result]) -> dict[str, Any]:
    scored = [result["metrics"] for result in results if result["metrics"] is not None]
    excluded = Counter(result["excluded"] for result in results)
    return {
        "processed": len(results),
        "scored": len(scored),
        "abstention": excluded["abstention"],
        "unlabeled": excluded["unlabeled"],
        "redactions": sum(result["redactions"] for result in results),
        "metrics": {key: mean(row[key] for row in scored) for key in scored[0]} if scored else {},
    }


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, encoding="utf-8").strip()


def render_report(report: dict[str, Any]) -> str:
    overall = report["overall"]
    columns = [
        f"{metric}@{k}" for k in CUTOFFS for metric in ("recall_any", "recall_all", "ndcg_any")
    ]
    lines = [
        f"# LongMemEval-S {report['scope']} retrieval run",
        "",
        f"Processed {overall['processed']} of {CASE_COUNT} cases in {report['elapsed_seconds']:.1f} s. "
        f"Scored {overall['scored']}, with {overall['abstention']} abstention and "
        f"{overall['unlabeled']} unlabeled cases excluded.",
        "",
        "| Question type | Scored | " + " | ".join(columns) + " |",
        "| --- | ---: | " + " | ".join("---:" for _ in columns) + " |",
    ]
    for group, row in [("Overall", overall), *report["by_question_type"].items()]:
        scores = [
            f"{row['metrics'][key]:.4f}" if key in row["metrics"] else "N/A" for key in columns
        ]
        lines.append(f"| {group} | {row['scored']} | " + " | ".join(scores) + " |")
    command = report["command"]
    command_line = subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
    lines.extend(["", "## Reproduce", "", "```sh", command_line, "```", ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path, help="Pinned cleaned S JSON")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--limit", type=int, help="Process only the first N cases for a smoke run")
    args = parser.parse_args()
    if args.limit is not None and not 1 <= args.limit < CASE_COUNT:
        parser.error(f"--limit must be between 1 and {CASE_COUNT - 1}")

    started = time.perf_counter()
    sys.path.insert(0, str(ROOT / "src"))
    from memory_fabric import __version__

    cases = load_dataset(args.dataset)[: args.limit]
    revision = git("rev-parse", "HEAD")
    dirty = bool(git("status", "--porcelain"))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory() as temp:
        scratch = Path(temp)
        os.environ["MEMORY_FABRIC_HOME"] = str(scratch / "memory-home")
        os.environ["MEMORY_FABRIC_DIARY"] = "0"
        os.environ["MEMORY_FABRIC_MAP_AUTOREGEN"] = "0"
        for number, case in enumerate(cases, start=1):
            results.append(evaluate_case(case, scratch))
            if number % 25 == 0 or number == len(cases):
                print(f"Processed {number}/{len(cases)} cases", file=sys.stderr, flush=True)

    report = {
        "benchmark": "LongMemEval-S cleaned session retrieval",
        "scope": "full" if args.limit is None else "smoke",
        "dataset_revision": DATASET_REVISION,
        "dataset_sha256": DATASET_SHA256,
        "git_revision": revision,
        "git_working_tree_dirty": dirty,
        "memory_fabric_version": __version__,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "settings": {
            "retriever": "Memory Fabric indexed keyword search",
            "semantic": False,
            "include_related": False,
            "global_memory": "empty",
            "diary": False,
            "map_autoregen": False,
            "transcript_roles": ["user", "assistant"],
            "cutoffs": CUTOFFS,
        },
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "command": ["python", "benchmarks/longmemeval/run.py", *sys.argv[1:]],
        "overall": summarize(results),
        "by_question_type": {
            kind: summarize([result for result in results if result["question_type"] == kind])
            for kind in sorted({result["question_type"] for result in results})
        },
    }
    with (args.output_dir / "questions.jsonl").open("w", encoding="utf-8") as handle:
        for result in results:
            print(json.dumps(result), file=handle)
    (args.output_dir / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (args.output_dir / "report.md").write_text(render_report(report), encoding="utf-8")
    print(args.output_dir / "report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
