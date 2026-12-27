"""Load, classify, and rank the sources for a context pack."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from memory_fabric.paths import global_memory_dir, local_memory_dir
from memory_fabric.storage._evidence import note_rank_text
from memory_fabric.storage._shared import (
    _CLOSED_WITHOUT_SUCCESSOR,
    PRIORITY_ORDER,
    _is_direct_memory_path,
    _is_ignored_local_memory_path,
    _is_steering_file,
    _is_store_path,
    _path_to_store_path,
    _read_memory_path,
    _retrieval_status,
    _safe_parse_for_sort,
    _searchable_paths,
    _steering_context_enabled,
    estimate_tokens,
)
from memory_fabric.storage.close import (
    is_history_role,
    role_for_section_key,
)
from memory_fabric.storage.hygiene import (
    steering_body_is_placeholder,
)
from memory_fabric.storage.ranking import (
    blended_score,
    bm25_scores,
    is_commit_capture,
    tokenize,
)

_STEERING_WARN_FRACTION = 0.5


def _startup_mode() -> str:
    mode = (os.environ.get("MEMORY_FABRIC_STARTUP_MODE") or "maps").strip().lower()
    return mode if mode in {"maps", "full"} else "maps"


def _load_always_on(
    cwd: str,
    memory_dir: Path,
    fragments: list[str],
    included: list[str],
    warnings: list[str],
) -> list[tuple[str, int]]:
    """Tier 0 + memory prompt + steering. Returns (label, tokens) for budget warnings."""
    costs: list[tuple[str, int]] = []
    tier0 = global_memory_dir() / "directives.md"
    if tier0.exists():
        text = tier0.read_text(encoding="utf-8")
        fragment = _format_fragment("global/directives", text)
        fragments.append(fragment)
        included.append("global/directives")
        costs.append((str(tier0), estimate_tokens(fragment)))
    else:
        warnings.append(f"Tier 0 directives not found: {tier0}")

    prompt_path = memory_dir / "memory_prompt.txt"
    if prompt_path.exists():
        try:
            p_text = prompt_path.read_text(encoding="utf-8").strip()
            if p_text:
                fragment = _format_fragment(
                    "local/memory_prompt", f"Memory Prompt Steering Instructions:\n{p_text}"
                )
                fragments.append(fragment)
                included.append("local/memory_prompt")
                costs.append((str(prompt_path), estimate_tokens(fragment)))
        except Exception as exc:  # noqa: BLE001 - reported via warnings, not swallowed.
            warnings.append(f"Failed to read memory_prompt.txt: {exc}")

    for path in _steering_section_files(memory_dir):
        section_name, metadata, body, read_warning = _read_memory_path(path)
        if read_warning:
            warnings.append(read_warning)
            continue
        if steering_body_is_placeholder(body):
            warnings.append(
                f"Skipped placeholder steering file {path.name} so it does not "
                "occupy the always-on budget."
            )
            continue
        status = _retrieval_status(metadata).strip().lower()
        successor = str(metadata.get("superseded_by") or "").strip()
        # Age-only stale is not a reason to hide steering. Stub only when a
        # successor closed it or evidence is broken.
        if successor or status in {"broken-evidence", _CLOSED_WITHOUT_SUCCESSOR}:
            summary = str(metadata.get("summary") or "").strip()
            reason = f"closed by `{successor}`" if successor else status
            prefix = f"Summary: {summary}\n\n" if successor and status != "broken-evidence" else ""
            body = f"{prefix}[closed steering — full body omitted ({reason})]\n"
            warnings.append(f"Packed closed steering `{path.name}` as a stub ({reason}).")
        key = f"local/{section_name}"
        fragment = _format_fragment(key, body, metadata)
        fragments.append(fragment)
        included.append(key)
        costs.append((str(path), estimate_tokens(fragment)))
    return costs


def _warn_steering_budget(
    costs: list[tuple[str, int]], max_tokens: int, warnings: list[str]
) -> None:
    total = sum(tok for _label, tok in costs)
    if max_tokens <= 0 or total <= max_tokens * _STEERING_WARN_FRACTION:
        return
    named = ", ".join(f"{Path(label).name} (~{tok} tokens)" for label, tok in costs)
    warnings.append(
        f"Always-on steering + Tier 0 consume ~{total} tokens "
        f"({total / max_tokens:.0%} of the {max_tokens}-token budget): {named}. "
        "Trim those files or raise MEMORY_FABRIC_TOKEN_BUDGET."
    )


def _collect_startup_maps(
    memory_dir: Path, warnings: list[str], omitted: list[str]
) -> list[dict[str, Any]]:
    """Read root maps, with the store index as a fallback for legacy workspaces."""
    paths: list[Path] = []
    if memory_dir.exists():
        for path in sorted(memory_dir.glob("*.md")):
            if _is_direct_memory_path(path) and _is_startup_map_path(memory_dir, path):
                paths.append(path)
    store_index = memory_dir / "memory-store" / "index.md"
    if (
        not any(path.stem != "index" for path in paths)
        and _is_direct_memory_path(store_index)
        and store_index.is_file()
    ):
        paths.append(store_index)
    sections: list[dict[str, Any]] = []
    for path in paths:
        section_name, metadata, body, read_warning = _read_memory_path(path)
        if read_warning:
            warnings.append(read_warning)
            omitted.append(str(path))
            continue
        section_key = _section_key(path, section_name)
        sections.append(
            {
                "key": section_key,
                "text": body,
                "metadata": metadata,
                "path": path,
                "rank_text": note_rank_text(path.stem, metadata, body),
                "original_index": len(sections),
            }
        )
    return sections


def _collect_sections_full_scan(
    cwd: str,
    memory_dir: Path,
    query: str | None,
    warnings: list[str],
    omitted: list[str],
) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    maps_only = query is None and _startup_mode() == "maps"
    for path in _ordered_context_files(cwd):
        if maps_only and not _is_startup_map_path(memory_dir, path):
            continue
        section_key_guess = str(path).replace("\\", "/")
        if query is None and is_commit_capture(section_key_guess):
            continue
        section_name, metadata, body, read_warning = _read_memory_path(path)
        if read_warning:
            warnings.append(read_warning)
            omitted.append(str(path))
            continue
        section_key = _section_key(path, section_name)
        if query is None and is_history_role(
            role_for_section_key(section_key, role=str(metadata.get("role") or "") or None)
        ):
            continue
        sections.append(
            {
                "key": section_key,
                "text": body,
                "metadata": metadata,
                "path": path,
                "rank_text": note_rank_text(path.stem, metadata, body),
                "original_index": len(sections),
            }
        )
    return sections


def _collect_sections_from_index(
    cwd: str,
    memory_dir: Path,
    query: str | None,
    warnings: list[str],
) -> list[dict[str, Any]] | None:
    try:
        from memory_fabric.storage.index import close_quietly, load_rows, sync_index
    except Exception:  # noqa: BLE001 - index is optional; fall back to full scan.
        return None
    conn = sync_index(cwd)
    if conn is None:
        return None
    try:
        rows = load_rows(conn, memory_dir)
    finally:
        close_quietly(conn)
    if not rows:
        return None
    maps_only = query is None and _startup_mode() == "maps"
    sections: list[dict[str, Any]] = []
    for row in rows:
        if row.is_steering:
            continue
        if maps_only and not row.is_map:
            continue
        if query is None and is_commit_capture(row.section_key):
            continue
        row_role = getattr(row, "role", "") or ""
        if query is None and is_history_role(
            role_for_section_key(row.section_key, role=row_role or None)
        ):
            continue
        sections.append(
            {
                "key": row.section_key,
                "text": None,
                "metadata": {
                    "summary": row.summary,
                    "priority": row.priority,
                    "title": row.title,
                    "last_updated": row.last_updated,
                    "tags": row.tags,
                    "evidence": row.evidence,
                    "review_status": row.review_status,
                    "superseded_by": row.superseded_by,
                    "store_path": row.store_path,
                    "role": row_role,
                },
                "path": row.path,
                "rank_text": row.rank_text,
                "original_index": len(sections),
            }
        )
    return sections


def _ensure_section_body(item: dict[str, Any], warnings: list[str], omitted: list[str]) -> bool:
    """Load the file body for an index row. Returns False if unreadable."""
    if item.get("text") is not None:
        return True
    path: Path = item["path"]
    if not _is_direct_memory_path(path):
        omitted.append(item["key"])
        return False
    section_name, metadata, body, read_warning = _read_memory_path(path)
    if read_warning:
        warnings.append(read_warning)
        omitted.append(item["key"])
        return False
    if (
        _retrieval_status(metadata) in {"broken-evidence", _CLOSED_WITHOUT_SUCCESSOR}
        or str(metadata.get("superseded_by") or "").strip()
    ):
        omitted.append(item["key"])
        return False
    item["text"] = body
    item["metadata"] = metadata
    item["key"] = _section_key(path, section_name)
    return True


def _rank_sections(sections: list[dict[str, Any]], query: str | None) -> None:
    if not sections:
        return
    query_tokens = tokenize(query or "")
    if query_tokens:
        docs = [tokenize(str(item.get("rank_text") or item.get("text") or "")) for item in sections]
        scores = bm25_scores(query_tokens, docs)
    else:
        scores = [1.0] * len(sections)
    for item, raw in zip(sections, scores, strict=True):
        metadata = item["metadata"]
        item["score"] = blended_score(
            raw,
            str(metadata.get("priority") or "medium"),
            str(metadata.get("last_updated") or ""),
            key=str(item["key"]),
            query_present=bool(query_tokens),
            review_status=_retrieval_status(metadata) or None,
            superseded_by=str(metadata.get("superseded_by") or "") or None,
            role=str(metadata.get("role") or "") or None,
        )
    sections.sort(key=lambda x: (x["score"], -x["original_index"]), reverse=True)


def _is_startup_map_path(memory_dir: Path, path: Path) -> bool:
    """Root maps and memory-store/index.md — no granular store bodies."""
    if path == memory_dir / "memory-store" / "index.md":
        return True
    if path.parent == memory_dir and path.suffix == ".md":
        if path == memory_dir / "consolidated_memory.md":
            return False
        return not _is_steering_file(path)
    return False


def _steering_section_files(memory_dir: Path) -> list[Path]:
    """Root steering section files routed into context (always loaded in full).

    Steering files with an effective ``context: false`` flag are excluded
    entirely: they are distributed through `sync-agents` per-tool files
    instead, and never compete for the token budget either.
    """
    if not memory_dir.exists():
        return []
    return [
        path
        for path in sorted(memory_dir.glob("*.md"))
        if _is_direct_memory_path(path)
        and not _is_ignored_local_memory_path(memory_dir, path)
        and _is_steering_file(path)
        and _steering_context_enabled(path)
    ]


def _ordered_context_files(cwd: str) -> list[Path]:
    """Budget-competing memory files, ordered strictly by priority.

    Store-first model: local map files and memory-store files are interleaved in
    one priority-sorted sequence — no flat-before-store bias. Steering sections
    are excluded here because `read_combined_context` always loads them in full.
    """
    memory_dir = local_memory_dir(cwd)
    safe_paths = [path for path in _searchable_paths(memory_dir) if _is_direct_memory_path(path)]
    local_files = [
        path
        for path in safe_paths
        if not _is_ignored_local_memory_path(memory_dir, path)
        and not _is_store_path(memory_dir, path)
        and not _is_steering_file(path)
    ]
    global_files = [
        path
        for path in _searchable_paths(global_memory_dir())
        if path.name != "directives.md" and _is_direct_memory_path(path)
    ]
    store_files = [p for p in safe_paths if p.name != "index.md" and _is_store_path(memory_dir, p)]

    def sort_key(path: Path) -> tuple[int, int, str, str]:
        metadata, _body, _warning = _safe_parse_for_sort(path)
        priority = str(metadata.get("priority") or "medium")
        index_rank = 0 if path == memory_dir / "index.md" else 1
        return (PRIORITY_ORDER.get(priority, 1), index_rank, path.name, str(path))

    # `low` is rank 2 in PRIORITY_ORDER; the previous `>= 3` comparison silently
    # dropped low-priority files from the context entirely.
    budgeted = local_files + store_files
    high_and_medium = [p for p in budgeted if sort_key(p)[0] in {0, 1}]
    low = [p for p in budgeted if sort_key(p)[0] >= 2]

    return sorted(high_and_medium, key=sort_key) + sorted(global_files) + sorted(low, key=sort_key)


def _section_key(path: Path, section: str) -> str:
    # Check if path is inside memory-store/
    parts = path.parts
    for i, part in enumerate(parts):
        if part == "memory-store" and i > 0:
            store_root = Path(*parts[: i + 1])
            try:
                sp = _path_to_store_path(store_root, path)
                return f"store/{sp}"
            except ValueError:
                pass
    if ".ai-memory" in parts:
        return f"local/{section}"
    return f"global/{section}"


def _format_fragment(section: str, text: str, metadata: dict[str, Any] | None = None) -> str:
    fields = [f"memory-fabric:{section}"]
    if metadata:
        priority = str(metadata.get("priority") or "").lower()
        if priority in PRIORITY_ORDER:
            fields.append(f"priority={priority}")
        updated = str(metadata.get("last_updated") or "")[:10]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated):
            fields.append(f"updated={updated}")
    return f"<!-- {' | '.join(fields)} -->\n{text.strip()}".rstrip()
