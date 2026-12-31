"""Regression checks for LongMemEval-S ranking, scoring, and case isolation."""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "benchmarks" / "longmemeval" / "run.py"
SPEC = importlib.util.spec_from_file_location("longmemeval_runner", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)


def test_multi_session_metrics_at_both_cutoffs() -> None:
    ranked = ["first", "a", "b", "c", "d", "second"]
    metrics = bench.session_metrics(ranked, {"first", "second"})
    assert metrics["recall_any@5"] == 1
    assert metrics["recall_all@5"] == 0
    assert metrics["recall_all@10"] == 1
    ideal = 1 + 1 / math.log2(3)
    assert metrics["ndcg_any@5"] == pytest.approx(1 / ideal)
    assert metrics["ndcg_any@10"] == pytest.approx((1 + 1 / math.log2(7)) / ideal)


def test_case_retrieval_isolated_and_ranked_by_transcript(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "0")
    case = {
        "question_id": "known",
        "question_type": "single-session-assistant",
        "question": "cobalt anemometer",
        "haystack_session_ids": ["duplicate", "duplicate", "answer_goldtoken"],
        "haystack_dates": ["2024/06/01", "2024/06/02", "2024/06/03"],
        "haystack_sessions": [
            [{"role": "user", "content": "I bought a cobalt pen and an anemometer."}],
            [{"role": "user", "content": "The anemometer arrived with a cobalt case."}],
            [{"role": "assistant", "content": "The cobalt anemometer is in the shed."}],
        ],
        "answer_session_ids": ["answer_goldtoken"],
    }
    first = bench.evaluate_case(case, tmp_path)
    assert first["ranked_session_ids"] == ["answer_goldtoken", "duplicate"]
    assert first["metrics"]["recall_all@5"] == 1

    id_only = bench.evaluate_case(
        {**case, "question_id": "id_only", "question": "goldtoken"}, tmp_path
    )
    assert id_only["ranked_session_ids"] == []

    other_case = {
        **case,
        "question_id": "other_abs",
        "haystack_session_ids": ["other"],
        "haystack_dates": ["2024/06/01"],
        "haystack_sessions": [[{"role": "user", "content": "The peach tree is healthy."}]],
        "answer_session_ids": [],
    }
    abstention = bench.evaluate_case(other_case, tmp_path)
    assert abstention["ranked_session_ids"] == []
    assert abstention["excluded"] == "abstention"
    unlabeled = bench.evaluate_case({**other_case, "question_id": "unlabeled"}, tmp_path)
    assert unlabeled["excluded"] == "unlabeled"
    assert unlabeled["metrics"] is None

    summary = bench.summarize([first, abstention, unlabeled])
    assert summary["processed"] == 3
    assert summary["scored"] == summary["abstention"] == summary["unlabeled"] == 1
    assert summary["metrics"]["recall_all@5"] == 1
    assert list(tmp_path.iterdir()) == []


def test_rejects_an_unpinned_dataset(tmp_path: Path) -> None:
    dataset = tmp_path / "dataset.json"
    dataset.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        bench.load_dataset(dataset)
