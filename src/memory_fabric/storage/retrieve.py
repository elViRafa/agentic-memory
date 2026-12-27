"""Task-scoped retrieval of current evidence and historical leads."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from memory_fabric.contracts import ContextBundle, StoreReference
from memory_fabric.diary.roles import classify_role
from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import local_memory_dir, project_root
from memory_fabric.storage._evidence import (
    EvidenceState,
    current_successor,
    evidence_file_reference,
    evidence_state,
    identifiers,
    normalized_file_reference,
    note_rank_text,
    open_file_reference,
    query_passage,
    query_tokens,
    topical_match,
)
from memory_fabric.storage._shared import (
    _is_direct_memory_path,
    _is_steering_file,
    _read_memory_path,
    _retrieval_status,
    _searchable_paths,
    _store_reference,
    estimate_tokens,
)
from memory_fabric.storage.close import role_for_section_key
from memory_fabric.storage.context import (
    _assemble_fragments,
    _collect_sections_from_index,
    _file_share_cap_tokens,
    _format_fragment,
    _load_always_on,
    _resolve_token_budget,
    _section_key,
    _warn_steering_budget,
    _with_pack_stats,
)
from memory_fabric.storage.ranking import blended_score, bm25_scores, tokenize
from memory_fabric.storage.related import distinct_repos, load_related_repos

_DEFAULT_K = 8


@dataclass(frozen=True)
class _TaskFragment:
    key: str
    text: str
    state: EvidenceState
    excerpt: bool = False


def context_for_task(
    cwd: str,
    query: str,
    files_open: list[str] | None = None,
    max_tokens: int | None = None,
    top_k: int = _DEFAULT_K,
    *,
    include_related: bool = False,
) -> ContextBundle:
    """Return always-on steering and relevant evidence within the task budget."""
    max_tokens = _resolve_token_budget(max_tokens)
    warnings: list[str] = []
    steering_keys: list[str] = []
    steering: list[str] = []
    memory_dir = local_memory_dir(cwd)
    costs = _load_always_on(cwd, memory_dir, steering, steering_keys, warnings)
    _warn_steering_budget(costs, max_tokens, warnings)

    candidates, index_used = _task_candidates(cwd, memory_dir, warnings)
    candidates = [item for item in candidates if item["key"] not in steering_keys]
    terms = query_tokens(query)[1]
    root = project_root(cwd).as_posix().rstrip("/").casefold()
    ranked = _rank_candidates(candidates, terms, files_open or [], root)
    if include_related:
        for repo in distinct_repos(load_related_repos(cwd, warnings)):
            linked = _scan_task_candidates(repo.notes(), warnings)
            for item in linked:
                item["source"] = repo.label
            candidates.extend(linked)
            ranked.extend(_rank_candidates(linked, terms, [], repo.root.as_posix().casefold()))
        ranked.sort(key=lambda item: (item["state"] == "current", item["score"]), reverse=True)
    cap = _file_share_cap_tokens(max_tokens)
    delivered: list[_TaskFragment] = []
    references: dict[str, StoreReference] = {}
    first_eligible = None

    for item in ranked:
        if len(delivered) >= top_k:
            break
        source = _load_task_source(item, warnings)
        if source is None:
            continue
        fragment, has_evidence = _task_fragment(source, terms, cap)
        if has_evidence and first_eligible is None:
            first_eligible = source
        if fragment is None:
            continue
        proposed = [*steering, *(part.text for part in delivered), fragment.text]
        if estimate_tokens(_assemble_fragments(proposed)) <= max_tokens:
            delivered.append(fragment)
            if reference := _store_reference(item["path"]):
                references[fragment.key] = reference

    fragments = [*steering, *(fragment.text for fragment in delivered)]
    text = _assemble_fragments(fragments)
    steering_tokens = estimate_tokens(_assemble_fragments(steering))
    included = [*steering_keys, *(fragment.key for fragment in delivered)]
    included_keys = set(included)
    priority_by_key = {
        _display_key(item): str(item["metadata"].get("priority") or "medium") for item in candidates
    }
    for fragment in delivered:
        if fragment.excerpt:
            warnings.append(
                f"Truncated `{fragment.key}` to a query excerpt under the per-file share cap."
            )

    bundle: ContextBundle = {
        "text": text,
        "included_sections": included,
        "store_references": references,
        "mandatory_steering_tokens": steering_tokens,
        "omitted_sections": [key for key in priority_by_key if key not in included_keys],
        "token_budget": max_tokens,
        "estimated_tokens": estimate_tokens(text),
        "warnings": warnings,
    }
    scope = query.strip() or " ".join(files_open or []).strip()
    if scope:
        if any(fragment.state == "current" for fragment in delivered):
            bundle["retrieval_status"] = "matched"
        elif delivered:
            bundle["retrieval_status"] = "historical_only"
        elif first_eligible is not None:
            bundle["retrieval_status"] = "budget_limited"
            retry = _retry_budget(first_eligible, terms, steering, steering_tokens, max_tokens)
            bundle["suggested_retry_budget"] = retry
            warnings.append(
                f"Mandatory steering costs {steering_tokens} tokens. "
                f"Retry with max_tokens={retry} for the first eligible passage. "
                "A match can be a different note. Check the reference and passage."
            )
        else:
            bundle["retrieval_status"] = "no_match"

    return _with_pack_stats(
        cwd,
        bundle,
        startup_mode="full",
        index_used=index_used,
        query=scope,
        fragments=fragments,
        priority_by_key=priority_by_key,
    )


def _task_candidates(
    cwd: str, memory_dir: Path, warnings: list[str]
) -> tuple[list[dict[str, Any]], bool]:
    indexed = _collect_sections_from_index(cwd, memory_dir, "", warnings)
    if indexed is not None:
        return [item for item in indexed if classify_role(item["key"]) != "map"], True

    paths = sorted(_searchable_paths(memory_dir))
    return _scan_task_candidates(paths, warnings), False


def _scan_task_candidates(paths: Iterable[Path], warnings: list[str]) -> list[dict[str, Any]]:
    candidates = []
    seen: set[str] = set()
    for path in paths:
        if not _is_direct_memory_path(path) or _is_steering_file(path):
            continue
        section, metadata, body, warning = _read_memory_path(path)
        if warning:
            warnings.append(warning)
            continue
        key = _section_key(path, section)
        if key in seen or classify_role(key) == "map":
            continue
        seen.add(key)
        candidates.append(
            {
                "key": key,
                "metadata": metadata,
                "rank_text": note_rank_text(path.stem, metadata, body),
                "path": path,
            }
        )
    return candidates


def _display_key(item: dict[str, Any]) -> str:
    return f"{item['source']} {item['key']}" if item.get("source") else str(item["key"])


def _lifecycle(key: str, metadata: dict[str, Any]) -> tuple[EvidenceState, str]:
    successor = str(metadata.get("superseded_by") or "").strip()
    return evidence_state(
        key,
        _retrieval_status(metadata),
        successor,
        str(metadata.get("role") or ""),
    ), successor


def _rank_candidates(
    candidates: list[dict[str, Any]], terms: list[str], files: list[str], root: str
) -> list[dict[str, Any]]:
    open_paths = {normalized_file_reference(path, root) for path in files}
    open_paths.discard("")
    docs = [tokenize(item["rank_text"]) for item in candidates]
    scores = bm25_scores(terms, docs)
    exact = identifiers(terms)
    by_key = {item["key"]: item for item in candidates}
    lifecycle = {key: _lifecycle(key, item["metadata"]) for key, item in by_key.items()}
    store_lifecycle = {
        key.removeprefix("store/"): status
        for key, status in lifecycle.items()
        if key.startswith("store/")
    }
    ranked: dict[str, dict[str, Any]] = {}
    links: dict[str, tuple[float, str]] = {}
    for item, raw, words in zip(candidates, scores, docs, strict=True):
        key = item["key"]
        state, successor = lifecycle[key]
        if state == "broken":
            continue
        meta = item["metadata"]
        role = role_for_section_key(key, role=str(meta.get("role") or ""))
        reference = open_file_reference(item["rank_text"], files) if role == "failure" else ""
        evidence = ""
        if role in {"failure", "decisions"} or "/decisions/" in key:
            evidence = evidence_file_reference(meta.get("evidence"), open_paths, root)
        topical = topical_match(terms, exact, set(words), item["path"].stem)
        if not topical and (not (reference or evidence) or state == "historical"):
            continue
        file_boost = 3.0 if evidence else (2.0 if reference else 0.0)
        score = (
            blended_score(
                raw,
                str(meta.get("priority") or "medium"),
                str(meta.get("last_updated") or ""),
                key=key,
                query_present=True,
                role=str(meta.get("role") or "") or None,
            )
            + file_boost
        )
        ranked[key] = {
            **item,
            "score": score,
            "state": state,
            "reference": "" if topical else reference,
            "evidence_reference": evidence,
            "topical": topical,
        }

        if state == "closed":
            target = current_successor(successor, store_lifecycle)
            target_key = f"store/{target}"
            if target and (target_key not in links or score > links[target_key][0]):
                links[target_key] = (score, key.removeprefix("store/"))

    for key, (score, predecessor) in links.items():
        item = ranked.get(key) or {**by_key[key], "state": "current", "reference": "", "score": 0.0}
        ranked[key] = {**item, "score": max(score, item["score"]), "predecessor": predecessor}

    return sorted(
        ranked.values(),
        key=lambda item: (item["state"] == "current", item["score"]),
        reverse=True,
    )


@dataclass(frozen=True)
class _TaskSource:
    item: dict[str, Any]
    metadata: dict[str, Any]
    body: str
    first_line: int


def _load_task_source(item: dict[str, Any], warnings: list[str]) -> _TaskSource | None:
    path = item["path"]
    try:
        if not _is_direct_memory_path(path):
            return None
        raw = path.read_text(encoding="utf-8")
        metadata, body = parse_frontmatter(raw)
    except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
        warnings.append(f"{path}: {exc}")
        return None
    if _lifecycle(item["key"], metadata)[0] != item["state"]:
        return None
    return _TaskSource(item, metadata, body, raw[: len(raw) - len(body)].count("\n"))


def _retry_budget(
    source: _TaskSource, terms: list[str], steering: list[str], steering_tokens: int, requested: int
) -> int:
    # Raising the budget also grows the per-file cap and may replace an excerpt
    # with a full note. Re-render the same eligible source without extra IO or events.
    budget = max(requested + 1, steering_tokens + 64)
    while True:
        fragment, _ = _task_fragment(source, terms, _file_share_cap_tokens(budget))
        if fragment is not None:
            cost = estimate_tokens(_assemble_fragments([*steering, fragment.text]))
            if cost <= budget:
                return budget
            budget = max(cost, budget + budget // 4)
        else:
            budget *= 2


def _task_fragment(
    note: _TaskSource, terms: list[str], cap: int
) -> tuple[_TaskFragment | None, bool]:
    item, metadata, body = note.item, note.metadata, note.body
    state = item["state"]
    successor = str(metadata.get("superseded_by") or "").strip()
    key = _display_key(item)
    source = item.get("source", "")
    label = f"{source}\n\n" if source else ""
    if state == "closed":
        text = f"Historical lead (closed). `{key}` " + (
            f"closed by `{successor}`." if successor else "closed without a recorded successor."
        )
        fragment = _format_fragment(key, text, metadata)
        if estimate_tokens(fragment) > cap:
            return None, True
        return _TaskFragment(key, fragment, state), True

    if state == "historical":
        label += "Historical lead (stale). Verify before applying.\n\n"
    elif predecessor := item.get("predecessor"):
        label += f"Successor to `{predecessor}`.\n\n"

    if citation := item.get("evidence_reference"):
        evidence = metadata.get("evidence")
        if isinstance(evidence, list) and citation in evidence:
            label += f"Evidence: `{citation}`.\n\n"
        elif not (item.get("topical") or item["reference"]):
            return None, False

    fragment = _format_fragment(key, label + body.strip(), metadata)
    if estimate_tokens(fragment) <= cap:
        return _TaskFragment(key, fragment, state), True

    # Account for the source line before choosing how much of the passage fits.
    first_line = note.first_line
    char_limit = 3 * cap + 2 - len(_format_fragment(key, "", metadata)) - 1
    number, passage = query_passage(body, terms, char_limit, reference=item["reference"])
    source = f"{label}Source: `{key}`, line {first_line + number}.\n\n"
    if len(passage) + len(source) > char_limit:
        _, passage = query_passage(
            body, terms, char_limit - len(source), reference=item["reference"]
        )
    if not passage:
        return None, True
    text = source + passage
    return _TaskFragment(key, _format_fragment(key, text, metadata), state, excerpt=True), True
