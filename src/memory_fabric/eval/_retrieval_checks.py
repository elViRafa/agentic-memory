"""Evaluate retrieval readiness and quality."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from memory_fabric.contracts import EvalCategory, EvalCheck
from memory_fabric.eval._fixture_reader import _load_retrieval_cases
from memory_fabric.eval._retrieval_probe import _sentence_search_probe
from memory_fabric.eval._shared import (
    MEMORY_WEIGHTS,
    _category,
    _check,
)
from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import local_memory_dir
from memory_fabric.storage import read_combined_context
from memory_fabric.storage._shared import (
    FRAGMENT_MARKER,
)
from memory_fabric.storage.hygiene import (
    is_posture_path,
    store_priority_counts,
)


def _evaluate_retrieval_readiness(cwd: str) -> EvalCategory:
    checks: list[EvalCheck] = []
    try:
        default_context = read_combined_context(cwd, max_tokens=4000)
        checks.append(
            _check(
                "default_context_readable",
                "pass",
                "info",
                "Combined context can be read with the default token budget.",
                "Use read_combined_context from MCP clients for normal sessions.",
            )
        )
        if default_context["estimated_tokens"] <= default_context["token_budget"] + 100:
            checks.append(
                _check(
                    "default_context_budget",
                    "pass",
                    "info",
                    "Combined context fits the default token budget estimate.",
                    "Keep high-priority memories concise.",
                )
            )
        else:
            checks.append(
                _check(
                    "default_context_budget",
                    "warn",
                    "medium",
                    "Combined context is above the default token budget estimate.",
                    "Shorten low-value sections or improve summaries.",
                )
            )
    except Exception as exc:  # noqa: BLE001 - report operational retrieval failures.
        checks.append(
            _check(
                "default_context_failed",
                "fail",
                "high",
                f"Combined context read failed: {exc}",
                "Run ai-memory doctor and fix unreadable memory files.",
            )
        )

    try:
        small_context = read_combined_context(cwd, max_tokens=80)
        if small_context["omitted_sections"] and (
            "omitted because it exceeded" in small_context["text"]
            or "more sections omitted" in small_context["text"]
        ):
            checks.append(
                _check(
                    "small_budget_summaries",
                    "pass",
                    "info",
                    "Low-budget retrieval uses summaries instead of partial Markdown.",
                    "Keep summaries specific so fallback retrieval remains useful.",
                )
            )
        else:
            checks.append(
                _check(
                    "small_budget_summaries",
                    "warn",
                    "low",
                    "Low-budget retrieval did not exercise summary fallback.",
                    "This is acceptable for tiny memories; add content and re-run eval later.",
                )
            )
    except Exception as exc:  # noqa: BLE001
        checks.append(
            _check(
                "small_context_failed",
                "fail",
                "medium",
                f"Low-budget retrieval failed: {exc}",
                "Fix retrieval errors before relying on token-budgeted context.",
            )
        )

    return _category("retrieval_readiness", MEMORY_WEIGHTS["retrieval_readiness"], checks)


_RETRIEVAL_FIXTURE_MIN_STORE_FILES = 50


def _store_file_count(memory_dir: Path) -> int:
    store = memory_dir / "memory-store"
    if not store.is_dir():
        return 0
    high, total = store_priority_counts(store)
    del high
    return total


def _live_posture_pack_probe(cwd: str, memory_dir: Path) -> EvalCheck | None:
    """Built-in pack probe: ``current posture`` must include the live posture file.

    Skips when the store has no posture file. Fails when a posture file exists
    but is omitted, or when a superseded file leaks into the pack.
    """
    from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
    from memory_fabric.storage._shared import _iter_markdown_files, _path_to_store_path

    store = memory_dir / "memory-store"
    if not store.is_dir():
        return None
    posture_paths: list[str] = []
    for path in _iter_markdown_files(store):
        if path.name == "index.md":
            continue
        try:
            store_path = _path_to_store_path(store, path)
            metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError, ValueError):
            continue
        if str(metadata.get("superseded_by") or "").strip():
            continue
        status = str(metadata.get("review_status") or "").strip().lower()
        if status in {"stale", "broken-evidence"}:
            continue
        if is_posture_path(store_path, role=str(metadata.get("role") or "") or None):
            posture_paths.append(store_path)
    if not posture_paths:
        return None
    try:
        pack = read_combined_context(cwd, query="current posture")
    except Exception as exc:  # noqa: BLE001
        return _check(
            "live_posture_pack_probe",
            "fail",
            "high",
            f"current posture pack failed: {exc}",
            "Fix read_combined_context so the live posture file is always packed.",
        )
    included = [
        str(s).removeprefix("store/").strip("/")
        for s in (pack.get("included_sections") or [])
        if str(s).startswith("store/")
    ]
    hit = [p for p in posture_paths if p in included]
    if not hit:
        return _check(
            "live_posture_pack_probe",
            "fail",
            "high",
            f"query='current posture' omitted live posture file(s) {posture_paths}; "
            f"included={included[:12]}",
            "Pin current-posture in every pack and demote superseded next-session notes.",
        )
    parts = FRAGMENT_MARKER.split(str(pack.get("text") or ""))
    fragments = dict(zip(parts[1::2], parts[2::2], strict=True))
    leaked: list[str] = []
    for path in _iter_markdown_files(store):
        if path.name == "index.md":
            continue
        try:
            store_path = _path_to_store_path(store, path)
            if store_path not in included:
                continue
            metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError, ValueError):
            continue
        successor = str(metadata.get("superseded_by") or "").strip()
        if not successor:
            continue
        # Closed-by one-liners are intentional; only fail when the full body leaks.
        fragment = fragments.get(f"store/{store_path}", "")
        if f"closed by `{successor}`" in fragment and "\n---\n" not in fragment:
            continue
        leaked.append(store_path)
    if leaked:
        return _check(
            "live_posture_pack_probe",
            "fail",
            "high",
            f"query='current posture' leaked superseded files {leaked}; posture hits={hit}",
            "Keep superseded_by files out of the posture pack (closed-by one-liners are allowed).",
        )
    return _check(
        "live_posture_pack_probe",
        "pass",
        "info",
        f"query='current posture' included live posture {hit} and no superseded leaks.",
        "Keep the posture pin and superseded demotion on the write/dream path.",
    )


def _evaluate_retrieval_quality(
    cwd: str, *, store_bodies: Iterable[tuple[Path, str]] | None = None
) -> EvalCategory:
    """Score pack tasks + precision@k from a local retrieval fixture.

    Driven by ``.ai-memory/evals/retrieval.yaml`` (or ``.json``). No LLM.
    Large stores (≥50 granular files) without fixtures fail. A sentence probe
    and a live-posture pack probe always run when applicable.
    """
    from memory_fabric.storage.search import keyword_search

    memory_dir = local_memory_dir(cwd)
    yaml_path = memory_dir / "evals" / "retrieval.yaml"
    json_path = memory_dir / "evals" / "retrieval.json"
    cases = _load_retrieval_cases(yaml_path if yaml_path.exists() else json_path)
    checks: list[EvalCheck] = []
    checks.extend(_contradiction_pack_hygiene_checks(memory_dir))
    checks.append(_sentence_search_probe(cwd, store_bodies=store_bodies))
    posture_probe = _live_posture_pack_probe(cwd, memory_dir)
    if posture_probe is not None:
        checks.append(posture_probe)

    if not cases:
        store_n = _store_file_count(memory_dir)
        if store_n >= _RETRIEVAL_FIXTURE_MIN_STORE_FILES:
            checks.append(
                _check(
                    "retrieval_fixtures_absent",
                    "fail",
                    "high",
                    f"No .ai-memory/evals/retrieval.yaml on a {store_n}-file store — "
                    "retrieval quality is unmeasured.",
                    "Add {query, must_include_store_path / expected_store_paths} cases.",
                )
            )
        else:
            checks.append(
                _check(
                    "retrieval_fixtures_absent",
                    "pass",
                    "info",
                    "No .ai-memory/evals/retrieval.yaml — retrieval fixture cases not scored.",
                    "Add {query, must_include_store_path / expected_store_paths} cases.",
                )
            )
        return _category("retrieval_quality", MEMORY_WEIGHTS["retrieval_quality"], checks)

    try:
        bundle = read_combined_context(cwd)
        if bundle["estimated_tokens"] <= bundle["token_budget"]:
            checks.append(
                _check(
                    "retrieval_budget_fit",
                    "pass",
                    "info",
                    "Combined context fits its stated token budget.",
                    "Keep maps-first packing so the budget stays honest.",
                )
            )
        else:
            checks.append(
                _check(
                    "retrieval_budget_fit",
                    "fail",
                    "high",
                    f"Combined context used {bundle['estimated_tokens']} tokens "
                    f"against a {bundle['token_budget']} budget.",
                    "Fix the packer so estimated_tokens never exceeds token_budget.",
                )
            )
    except Exception as exc:  # noqa: BLE001
        checks.append(
            _check(
                "retrieval_budget_failed",
                "fail",
                "high",
                f"Budget-fit check failed: {exc}",
                "Run ai-memory doctor.",
            )
        )

    for index, case in enumerate(cases):
        query = str(case.get("query") or "")
        if not query:
            continue
        must_include: list[str] = []
        raw_include = case.get("must_include_store_path")
        if isinstance(raw_include, str) and raw_include.strip():
            must_include = [raw_include.strip().strip("/")]
        elif case.get("must_include_store_paths"):
            must_include = [
                str(p).strip("/") for p in case["must_include_store_paths"] if str(p).strip()
            ]
        elif case.get("expected_store_paths"):
            must_include = [
                str(p).strip("/") for p in case["expected_store_paths"] if str(p).strip()
            ]
        must_exclude: list[str] = []
        raw_exclude = case.get("must_exclude_store_path")
        if isinstance(raw_exclude, str) and raw_exclude.strip():
            must_exclude = [raw_exclude.strip().strip("/")]
        elif case.get("must_exclude_store_paths"):
            must_exclude = [
                str(p).strip("/") for p in case["must_exclude_store_paths"] if str(p).strip()
            ]
        k = int(case.get("k") or 5)
        use_pack = bool(
            case.get("use_pack")
            or raw_include
            or case.get("must_include_store_paths")
            or raw_exclude
            or case.get("must_exclude_store_paths")
        )

        if use_pack:
            try:
                pack = read_combined_context(cwd, query=query)
            except Exception as exc:  # noqa: BLE001
                checks.append(
                    _check(
                        f"retrieval_pack_case_{index}",
                        "fail",
                        "high",
                        f"query={query!r} pack failed: {exc}",
                        "Fix read_combined_context for task queries.",
                    )
                )
                continue
            included = [
                str(s).removeprefix("store/").strip("/")
                for s in (pack.get("included_sections") or [])
            ]
            missing = [p for p in must_include if p not in included]
            leaked = [p for p in must_exclude if p in included]
            ok = not missing and not leaked
            checks.append(
                _check(
                    f"retrieval_pack_case_{index}",
                    "pass" if ok else "fail",
                    "high" if not ok else "info",
                    f"query={query!r} must_include={must_include} missing={missing} "
                    f"must_exclude={must_exclude} leaked={leaked}",
                    "Fix ranking so live handoffs beat stale / superseded entries.",
                )
            )
            continue

        expected = must_include
        if not expected:
            continue
        results = keyword_search(cwd, query, max_results=k)
        hit_paths = []
        for result in results:
            section = result.get("section") or ""
            if section.startswith("store:"):
                hit_paths.append(section[len("store:") :])
        hits = [p for p in expected if p in hit_paths]
        recall = len(hits) / len(expected)
        precision = (len(hits) / len(hit_paths)) if hit_paths else 0.0
        ok = recall >= 1.0
        checks.append(
            _check(
                f"retrieval_case_{index}",
                "pass" if ok else "fail",
                "high" if not ok else "info",
                f"query={query!r} recall@{k}={recall:.2f} precision@{k}={precision:.2f} "
                f"expected={expected} got={hit_paths}",
                "Fix ranking so the expected store path is in the top-k.",
            )
        )
    if not checks:
        checks.append(
            _check(
                "retrieval_cases_empty",
                "warn",
                "low",
                "Retrieval fixture file existed but contained no usable cases.",
                "Each case needs a query and expected_store_paths or must_include_store_path.",
            )
        )
    return _category("retrieval_quality", MEMORY_WEIGHTS["retrieval_quality"], checks)


def _contradiction_pack_hygiene_checks(memory_dir: Path) -> list[EvalCheck]:
    """Fail when index.md frontmatter ships a wall of contradiction spam."""
    index_path = memory_dir / "index.md"
    if not index_path.exists():
        return []
    try:
        metadata, _body = parse_frontmatter(index_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, FrontmatterError):
        return []
    contradictions = metadata.get("contradictions") or []
    if not isinstance(contradictions, list):
        return []
    count = len(contradictions)
    from memory_fabric.storage.contradictions import contradiction_pack_tokens

    tokens = contradiction_pack_tokens([str(item) for item in contradictions])
    if count == 0:
        return [
            _check(
                "contradiction_pack_hygiene",
                "pass",
                "info",
                "index.md has no contradiction pack entries.",
                "Keep pack surface small; full hits belong in evals/contradictions.json.",
            )
        ]
    if count > 8 or tokens > 150:
        return [
            _check(
                "contradiction_pack_hygiene",
                "fail",
                "high",
                f"index.md ships {count} contradiction strings (~{tokens} tokens) "
                "into the always-on pack.",
                "Keep pack ≤5 high-confidence hits; write full list to evals/contradictions.json.",
            )
        ]
    return [
        _check(
            "contradiction_pack_hygiene",
            "pass",
            "info",
            f"index.md contradiction pack is bounded ({count} entries, ~{tokens} tokens).",
            "Keep pack surface small.",
        )
    ]
