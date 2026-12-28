"""Assembling the full memory context bundle: relevance scoring, ordering, and
token-budget trimming across local sections, the semantic store, and global directives.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from memory_fabric.contracts import ContextBundle
from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import global_memory_dir, local_memory_dir
from memory_fabric.storage._context_sources import (
    _collect_sections_from_index as _collect_sections_from_index,
)
from memory_fabric.storage._context_sources import (
    _collect_sections_full_scan,
    _ensure_section_body,
    _rank_sections,
    _startup_mode,
)
from memory_fabric.storage._context_sources import _collect_startup_maps as _collect_startup_maps
from memory_fabric.storage._context_sources import _format_fragment as _format_fragment
from memory_fabric.storage._context_sources import _load_always_on as _load_always_on
from memory_fabric.storage._context_sources import _ordered_context_files as _ordered_context_files
from memory_fabric.storage._context_sources import _section_key as _section_key
from memory_fabric.storage._context_sources import _warn_steering_budget as _warn_steering_budget
from memory_fabric.storage._evidence import historical_lead, note_rank_text
from memory_fabric.storage._shared import (
    _CLOSED_WITHOUT_SUCCESSOR,
    FRAGMENT_MARKER,
    _has_broken_evidence,
    _is_direct_memory_path,
    _is_ignored_local_memory_path,
    _is_steering_file,
    _path_to_store_path,
    _read_memory_path,
    _retrieval_status,
    _walk_memory_files,
    estimate_tokens,
)
from memory_fabric.storage.close import (
    live_posture_body,
)
from memory_fabric.storage.hygiene import (
    MAP_QUERY_CAP_TOKENS,
    is_posture_path,
)

_DEFAULT_BUDGET = 4000
_FILE_SHARE_CAP_DEFAULT = 0.25
# Query packs give episodic journals and other oversized notes less than a quarter.
_QUERY_LARGE_SHARE = 0.15
_MIN_MAP_PREVIEW_TOKENS = 80
_COMPACT_OMISSION = (
    "{n} more sections omitted; search with keyword_search_tool or read memory-store/index.md"
)


def _resolve_token_budget(max_tokens: int | None) -> int:
    default = _DEFAULT_BUDGET
    try:
        env_budget = int(os.environ.get("MEMORY_FABRIC_TOKEN_BUDGET", ""))
        if env_budget > 0:
            default = env_budget
    except (ValueError, TypeError):
        pass
    if max_tokens is None:
        return default
    return max_tokens if max_tokens > 0 else default


def _file_share_cap_tokens(max_tokens: int) -> int:
    raw = os.environ.get("MEMORY_FABRIC_FILE_SHARE_CAP", "")
    try:
        fraction = float(raw) if raw else _FILE_SHARE_CAP_DEFAULT
    except (ValueError, TypeError):
        fraction = _FILE_SHARE_CAP_DEFAULT
    if not 0 < fraction <= 1:
        fraction = _FILE_SHARE_CAP_DEFAULT
    return max(1, int(max_tokens * fraction))


def _should_skip_startup_dump(query: str | None) -> bool:
    if query:
        return False
    flag = (os.environ.get("MEMORY_FABRIC_SKIP_STARTUP_DUMP") or "").strip().lower()
    return flag in {"1", "true", "yes"}


def _skip_dump_bundle(cwd: str, max_tokens: int) -> ContextBundle:
    text = (
        "Startup context was already delivered (MEMORY_FABRIC_SKIP_STARTUP_DUMP "
        "or the MCP Resource `memory-fabric://context/` was served this session). "
        "Skipping a second dump. Use `keyword_search_tool` or `context_for_task_tool` "
        "for task-scoped retrieval; read `memory-store/index.md` for the map.\n"
    )
    bundle: ContextBundle = {
        "text": text,
        "included_sections": [],
        "omitted_sections": [],
        "token_budget": max_tokens,
        "estimated_tokens": estimate_tokens(text),
        "warnings": [
            f"Skipped full startup dump for {cwd}; resource already injected or "
            "MEMORY_FABRIC_SKIP_STARTUP_DUMP is set."
        ],
    }
    return _with_pack_stats(
        cwd,
        bundle,
        startup_mode="skipped",
        index_used=False,
        query=None,
        posture_slot="unknown",
    )


def _cap_section_text(full_text: str, metadata: dict[str, Any], cap: int) -> tuple[str, bool]:
    """Trim a non-steering file to ``cap`` tokens: summary + leading body."""
    if estimate_tokens(full_text) <= cap:
        return full_text, False
    summary = str(metadata.get("summary") or "").strip()
    prefix = f"Summary: {summary}\n\n" if summary else ""
    text = prefix + full_text
    marker = "\n\n[truncated]\n"
    # Invert estimate_tokens, which uses a different divisor below 100 chars.
    divisor = 4 if cap >= 25 and len(text) + len(marker) >= 100 else 3
    limit = (cap + 1) * divisor - 1 if cap > 0 else 0
    if limit <= len(marker):
        return text[:limit], True
    head = text[: limit - len(marker)]
    line, separator, _ = head.rpartition("\n")
    if separator and line.strip():
        candidate = line.rstrip() + marker
        if estimate_tokens(candidate) <= cap:
            return candidate, True
    return head + marker, True


def _source_files_for_cache(memory_dir: Path) -> list[Path]:
    errors: list[str] = []
    files = [Path(entry.path) for _, entry in _walk_memory_files(memory_dir, errors=errors)]
    if errors or any(not _is_direct_memory_path(path) for path in files):
        raise OSError("Cannot establish consolidated cache freshness")
    return files


def _try_consolidated_cache(
    cwd: str,
    max_tokens: int,
    query: str | None,
) -> ContextBundle | None:
    """Return a cache hit, or None to fall through to the authoritative path."""
    if query or _startup_mode() != "full":
        return None
    memory_dir = local_memory_dir(cwd)
    consolidated_path = memory_dir / "consolidated_memory.md"
    tier0 = global_memory_dir() / "directives.md"
    if (
        not consolidated_path.exists()
        or tier0.exists()
        or not _is_direct_memory_path(consolidated_path)
    ):
        return None
    try:
        cache_mtime = consolidated_path.stat().st_mtime
        source_files = _source_files_for_cache(memory_dir)
        if any(p.stat().st_mtime > cache_mtime for p in source_files):
            return None
        content = consolidated_path.read_text(encoding="utf-8")
        parts = FRAGMENT_MARKER.split(content)
        if parts[0].strip():
            return None
        fragments: list[str] = []
        included: list[str] = []
        warnings: list[str] = []
        _load_always_on(cwd, memory_dir, fragments, included, warnings)
        steering_tokens = estimate_tokens(_assemble_fragments(fragments))
        # Cached steering must never override the current routing or placeholder policy.
        live_steering = {
            f"local/{path.stem}"
            for path in source_files
            if path.parent == memory_dir and _is_steering_file(path)
        }
        live_keys = {
            "store/" + _path_to_store_path(memory_dir / "memory-store", path)
            if path.is_relative_to(memory_dir / "memory-store")
            else f"local/{path.stem}"
            for path in source_files
        }
        for key, raw in zip(parts[1::2], parts[2::2], strict=True):
            if (
                key not in live_keys
                or key in live_steering
                or key in included
                or key == "local/memory_prompt"
                or key.startswith("store/reviews/")
            ):
                continue
            body = raw.lstrip("\n")
            metadata, body = parse_frontmatter(body) if body.startswith("---\n") else ({}, body)
            if (
                _has_broken_evidence(metadata)
                or metadata.get("closed_at")
                or historical_lead(key, metadata)
                or (key == "local/reviews" and metadata.get("generated"))
            ):
                continue
            if successor := str(metadata.get("superseded_by") or "").strip():
                body = f"Closed by `{successor}`."
            fragments.append(_format_fragment(key, body, metadata))
            included.append(key)
        full_content = _assemble_fragments(fragments)
        est_tokens = estimate_tokens(full_content)
        if not fragments or est_tokens > max_tokens:
            return None
        cached_bundle: ContextBundle = {
            "text": full_content,
            "included_sections": included,
            "omitted_sections": [],
            "token_budget": max_tokens,
            "estimated_tokens": est_tokens,
            "mandatory_steering_tokens": steering_tokens,
            "warnings": warnings,
        }
        return _with_pack_stats(
            cwd,
            cached_bundle,
            startup_mode="full",
            index_used=False,
            query=query,
            fragments=fragments,
            posture_slot="unknown",
        )
    except (OSError, UnicodeDecodeError, FrontmatterError):
        return None


def _posture_slot_eligible(metadata: dict[str, Any], store_path: str) -> bool:
    """True when a store file may occupy the always-pinned posture slot."""
    if str(metadata.get("superseded_by") or "").strip():
        return False
    status = _retrieval_status(metadata).strip().lower()
    if status in {"stale", "broken-evidence", _CLOSED_WITHOUT_SUCCESSOR}:
        return False
    role = str(metadata.get("role") or "") or None
    return is_posture_path(store_path, role=role)


def _iter_posture_candidate_paths(store_root: Path) -> list[Path]:
    """Filename-cheap posture candidates. Does not parse every store file.

    Maps-first packs must not walk/parse the granular tree. A targeted
    ``current-posture*.md`` glob finds the live page; ``role: posture`` files
    that already appear in ``sections`` are still considered by the caller.
    """
    found: list[Path] = []
    try:
        for path in store_root.rglob("current-posture*.md"):
            if (
                _is_direct_memory_path(path)
                and not _is_ignored_local_memory_path(store_root.parent, path)
                and path.is_file()
            ):
                found.append(path)
    except OSError:
        return []
    return found


def _select_live_posture(memory_dir: Path, sections: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the newest eligible posture file from ranked sections or cheap path scan."""
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in sections:
        key = str(item.get("key") or "")
        if not key.startswith("store/"):
            continue
        store_path = key[len("store/") :]
        metadata = item.get("metadata") or {}
        if not _posture_slot_eligible(metadata, store_path):
            continue
        candidates.append(item)
        seen.add(store_path)

    store_root = memory_dir / "memory-store"
    if store_root.is_dir():
        for path in _iter_posture_candidate_paths(store_root):
            try:
                store_path = _path_to_store_path(store_root, path)
            except ValueError:
                continue
            if store_path in seen:
                continue
            _section_name, metadata, body, read_warning = _read_memory_path(path)
            if read_warning or not _posture_slot_eligible(metadata, store_path):
                continue
            candidates.append(
                {
                    "key": f"store/{store_path}",
                    "text": body,
                    "metadata": metadata,
                    "path": path,
                    "rank_text": note_rank_text(path.stem, metadata, body),
                    "original_index": -1,
                }
            )

    if not candidates:
        return None

    def sort_key(item: dict[str, Any]) -> tuple[str, str]:
        meta = item.get("metadata") or {}
        return (str(meta.get("last_updated") or ""), str(item.get("key") or ""))

    return max(candidates, key=sort_key)


def _posture_slot_for_choice(
    chosen_key: str | None,
    *,
    found: bool,
    included: list[str],
    omitted: list[str],
) -> str:
    """Closed diary label from an already-selected posture key."""
    if not found or not chosen_key:
        return "absent"
    if chosen_key in included:
        return "included"
    if chosen_key in omitted:
        return "omitted"
    return "unknown"


def _pin_posture_section(
    memory_dir: Path,
    sections: list[dict[str, Any]],
    remaining: int,
    max_tokens: int,
    fragments: list[str],
    included: list[str],
    omitted: list[str],
    warnings: list[str],
) -> tuple[int, str]:
    """Always pack the live posture file after steering.

    Returns ``(tokens_used, posture_slot)`` where posture_slot is a closed
    diary label and never a section key.
    """
    chosen = _select_live_posture(memory_dir, sections)
    if chosen is None:
        return 0, "absent"
    key = str(chosen["key"])
    if key in included:
        return 0, "included"
    if not _ensure_section_body(chosen, warnings, omitted):
        return 0, _posture_slot_for_choice(key, found=True, included=included, omitted=omitted)
    # Pack only the live dated slice so earlier next-steps stay out of context.
    packed_body, _keep = live_posture_body(chosen["text"])
    cap = _file_share_cap_tokens(max_tokens)
    fragment, truncated = _capped_fragment(key, packed_body, chosen["metadata"], cap)
    cost = estimate_tokens(fragment)
    if cost > remaining:
        omitted.append(key)
        warnings.append(
            f"Live posture `{key}` did not fit the remaining budget ({remaining} tokens)."
        )
        return 0, "omitted"
    fragments.append(fragment)
    included.append(key)
    if truncated:
        warnings.append(f"Truncated `{key}` to the per-file share cap ({cap} tokens).")
    # Remove from competing sections so BM25 packing does not double-include.
    sections[:] = [item for item in sections if item.get("key") != key]
    if key in omitted:
        omitted[:] = [k for k in omitted if k != key]
    return cost, "included"


def _assemble_fragments(fragments: list[str]) -> str:
    if not fragments:
        return ""
    return "\n\n".join(fragments).strip() + "\n"


def _omission_notice_fragment(n: int) -> str:
    return _format_fragment("omission-notice", _COMPACT_OMISSION.format(n=n))


def _is_omission_notice(fragment: str) -> bool:
    return fragment.startswith("<!-- memory-fabric:omission-notice")


def _refresh_omission_notice(fragments: list[str], omitted: list[str]) -> None:
    fragments[:] = [f for f in fragments if not _is_omission_notice(f)]
    if omitted:
        fragments.append(_omission_notice_fragment(len(omitted)))


def _fit_to_budget(
    fragments: list[str],
    included: list[str],
    omitted: list[str],
    *,
    always_on_n: int,
    max_tokens: int,
    steering_used: int,
) -> None:
    """Keep the compact omission line; drop competing sections if the join is over budget.

    Always-on steering may legally exceed ``max_tokens``. Competing maps/store
    fragments must not. The post-join trim used to pop the omission notice first,
    leaving ``omitted_sections`` set with no textual cue — the Windows flake in
    ``test_compact_omission_line_not_per_section_placeholders``.
    """
    _refresh_omission_notice(fragments, omitted)
    if steering_used > max_tokens:
        return
    while estimate_tokens(_assemble_fragments(fragments)) > max_tokens:
        drop_at = None
        for i in range(len(fragments) - 1, -1, -1):
            if _is_omission_notice(fragments[i]) or i < always_on_n:
                continue
            drop_at = i
            break
        if drop_at is None:
            break
        fragments.pop(drop_at)
        competing_i = drop_at - always_on_n
        key = included.pop(always_on_n + competing_i)
        omitted.append(key)
        _refresh_omission_notice(fragments, omitted)


def _query_item_cap(key: str, full_text: str, max_tokens: int, default_cap: int) -> int:
    """Share cap for one file inside a query pack.

    Maps stay on the small map cap. Episodic files and any other note larger
    than a quarter of the budget take ``_QUERY_LARGE_SHARE`` so one journal
    cannot spend 1000 tokens of a 4000-token pack.
    """
    from memory_fabric.diary.roles import classify_role

    role = classify_role(key)
    if role == "map":
        return min(default_cap, MAP_QUERY_CAP_TOKENS)
    large_cap = max(1, int(max_tokens * _QUERY_LARGE_SHARE))
    if role == "episodic" or estimate_tokens(full_text) > default_cap:
        return min(default_cap, large_cap)
    return default_cap


def _pack_sections(
    sections: list[dict[str, Any]],
    remaining: int,
    max_tokens: int,
    fragments: list[str],
    included: list[str],
    omitted: list[str],
    warnings: list[str],
    *,
    query: str | None = None,
    startup_maps: bool = False,
) -> None:
    cap = _file_share_cap_tokens(max_tokens)
    compact_reserve = estimate_tokens(_omission_notice_fragment(999)) + 2
    packable = max(0, remaining - compact_reserve)
    if startup_maps and sections:
        # Leave room for each map in a crowded pack while keeping useful previews
        # when the budget is too small to give every map a slot.
        fair_share = packable // len(sections) - 2
        cap = min(cap, max(_MIN_MAP_PREVIEW_TOKENS, fair_share))
    query_present = bool(query and query.strip())

    for item in sections:
        key = item["key"]
        if packable <= 0:
            omitted.append(key)
            continue
        metadata = item.get("metadata") or {}
        score = float(item.get("score") or 0)
        successor = str(metadata.get("superseded_by") or "").strip()
        if (
            _retrieval_status(metadata) in {"broken-evidence", _CLOSED_WITHOUT_SUCCESSOR}
            or historical_lead(key, metadata)
            or (score <= 0 and (query_present or successor))
        ):
            # Closed facts stay out of the body but leave a one-line pointer.
            if successor and packable > 0:
                line = f"`{key}` closed by `{successor}`"
                fragment = _format_fragment(key, line, metadata)
                cost = estimate_tokens(fragment)
                if cost <= packable:
                    fragments.append(fragment)
                    included.append(key)
                    packable -= cost
                    continue
            omitted.append(key)
            continue
        if not _ensure_section_body(item, warnings, omitted):
            continue
        full_text = item["text"]
        metadata = item["metadata"]
        item_cap = cap
        if query_present:
            item_cap = _query_item_cap(key, full_text, max_tokens, cap)
        fragment, truncated = _capped_fragment(key, full_text, metadata, item_cap)
        cost = estimate_tokens(fragment)
        if cost <= packable:
            fragments.append(fragment)
            included.append(key)
            packable -= cost
            if truncated:
                warnings.append(f"Truncated `{key}` to the per-file share cap ({item_cap} tokens).")
        else:
            omitted.append(key)


def read_combined_context(
    cwd: str,
    max_tokens: int | None = None,
    query: str | None = None,
    *,
    startup_delivered: bool = False,
) -> ContextBundle:
    """Load and assemble the combined memory context.

    Args:
        cwd:        Project root directory.
        max_tokens: Token budget for context assembly. Defaults to the value of
                    ``MEMORY_FABRIC_TOKEN_BUDGET`` env var, or 4000 if not set.
        query:      Optional natural-language query. When provided, sections are
                    ranked by Okapi BM25 (plus priority and recency) before the
                    token budget is applied. Cache is bypassed when a query is
                    provided.
    """
    max_tokens = _resolve_token_budget(max_tokens)
    if (query is None and startup_delivered) or _should_skip_startup_dump(query):
        return _skip_dump_bundle(cwd, max_tokens)

    cached = _try_consolidated_cache(cwd, max_tokens, query)
    if cached is not None:
        return cached

    warnings: list[str] = []
    included: list[str] = []
    omitted: list[str] = []
    fragments: list[str] = []
    memory_dir = local_memory_dir(cwd)

    always_on = _load_always_on(cwd, memory_dir, fragments, included, warnings)
    _warn_steering_budget(always_on, max_tokens, warnings)
    always_on_n = len(fragments)
    used = estimate_tokens(_assemble_fragments(fragments))
    remaining = max_tokens - used

    # Maps-first no-query must not touch the store tree (or the SQLite index):
    # walking 1000 granular files to pack 6 maps is the p95 we are killing.
    sections: list[dict[str, Any]]
    index_used = False
    startup_maps = query is None and _startup_mode() == "maps"
    if startup_maps:
        sections = _collect_startup_maps(memory_dir, warnings, omitted)
    else:
        indexed = _collect_sections_from_index(cwd, memory_dir, query, warnings)
        index_used = indexed is not None
        sections = (
            indexed
            if indexed is not None
            else _collect_sections_full_scan(cwd, memory_dir, query, warnings, omitted)
        )

    _rank_sections(sections, query)
    posture_cost, posture_slot = _pin_posture_section(
        memory_dir,
        sections,
        remaining,
        max_tokens,
        fragments,
        included,
        omitted,
        warnings,
    )
    remaining -= posture_cost
    # Posture is always-on for this pack; protect it from budget trim like steering.
    always_on_n = len(fragments)
    _pack_sections(
        sections,
        remaining,
        max_tokens,
        fragments,
        included,
        omitted,
        warnings,
        query=query,
        startup_maps=startup_maps,
    )
    _fit_to_budget(
        fragments,
        included,
        omitted,
        always_on_n=always_on_n,
        max_tokens=max_tokens,
        steering_used=used,
    )

    text = _assemble_fragments(fragments)
    estimated = estimate_tokens(text)

    bundle: ContextBundle = {
        "text": text,
        "included_sections": included,
        "omitted_sections": omitted,
        "token_budget": max_tokens,
        "estimated_tokens": estimated,
        "mandatory_steering_tokens": used,
        "warnings": warnings,
    }
    priority_by_key = {
        str(item["key"]): str((item.get("metadata") or {}).get("priority") or "medium")
        for item in sections
    }
    return _with_pack_stats(
        cwd,
        bundle,
        startup_mode=_startup_mode() if query is None else "full",
        index_used=index_used,
        query=query,
        fragments=fragments,
        priority_by_key=priority_by_key,
        posture_slot=posture_slot,
    )


def _capped_fragment(key: str, body: str, metadata: dict[str, Any], cap: int) -> tuple[str, bool]:
    fragment = _format_fragment(key, body, metadata)
    if estimate_tokens(fragment) <= cap:
        return fragment, False
    header = _format_fragment(key, "", metadata)
    body_cap = max(0, cap - (len(header) + 3) // 3)
    capped, _ = _cap_section_text(body, metadata, body_cap)
    return _format_fragment(key, capped, metadata), True


def _with_pack_stats(
    cwd: str,
    bundle: ContextBundle,
    *,
    startup_mode: str,
    index_used: bool,
    query: str | None,
    fragments: list[str] | None = None,
    priority_by_key: dict[str, str] | None = None,
    posture_slot: str | None = None,
) -> ContextBundle:
    from memory_fabric.diary.instrument import record_context_pack
    from memory_fabric.diary.stats import attach_pack_stats

    finished = attach_pack_stats(
        bundle,
        priority_by_key=priority_by_key,
        startup_mode=startup_mode,
        index_used=index_used,
        query=query,
        fragments=fragments,
    )
    slot = posture_slot if posture_slot is not None else "unknown"
    record_context_pack(cwd, finished, query=query, posture_slot=slot)
    return finished
