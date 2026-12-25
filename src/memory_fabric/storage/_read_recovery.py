"""Explicit, project-local recovery for missing semantic reads."""

from __future__ import annotations

import json
from difflib import SequenceMatcher
from pathlib import Path

from memory_fabric.frontmatter import parse_frontmatter
from memory_fabric.paths import memory_store_dir
from memory_fabric.storage._evidence import evidence_state
from memory_fabric.storage._shared import (
    _is_direct_memory_path,
    _is_searchable_memory_path,
    _path_to_store_path,
    _resolve_store_file,
    _validate_store_path,
)


class MissingStoreRead(FileNotFoundError):
    """Keep the Python exception contract and carry one JSON object through MCP errors."""

    code = "memory_store_not_found"

    def __init__(self, store_path: str, suggestions: list[str]) -> None:
        self.suggestions = suggestions
        self.payload = {
            "code": self.code,
            "message": f"Memory store file not found: {store_path}",
            "suggestions": suggestions,
            "retry_from": store_path,
        }
        super().__init__(json.dumps(self.payload, ensure_ascii=False))


def _similarity(wanted: str, candidate: str) -> float:
    if candidate == wanted:
        return 3.0
    parent, _, name = wanted.rpartition("/")
    folder, _, leaf = candidate.rpartition("/")
    if name == leaf:
        return 2.0
    # Matching a large common directory prefix alone is not a useful lead.
    score = SequenceMatcher(None, name, leaf).ratio()
    if score < 0.65 or min(len(name), len(leaf)) < 3:
        return 0.0
    return score + (0.3 if parent == folder else 0.0)


def _suggestions(root: Path, wanted: str) -> list[str]:
    ranked = []
    if not root.is_dir() or not _is_direct_memory_path(root):
        return []
    for path in root.rglob("*.md"):
        if not _is_searchable_memory_path(root.parent, path):
            continue
        candidate = _path_to_store_path(root, path)
        try:
            _validate_store_path(candidate)
            score = _similarity(wanted, candidate)
            if not score or not _is_direct_memory_path(path) or not path.is_file():
                continue
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, RuntimeError, ValueError):
            continue
        state = evidence_state(
            f"store/{candidate}",
            str(meta.get("review_status") or ""),
            str(meta.get("superseded_by") or ""),
            str(meta.get("role") or ""),
        )
        if state == "current" and not meta.get("closed_at") and not meta.get("generated"):
            ranked.append((-score, candidate))
    return [candidate for _, candidate in sorted(ranked)[:3]]


def resolve_read(cwd: str, store_path: str) -> Path:
    """Only a literal canonical path can be opened. Display labels are hints."""
    wanted = store_path
    if store_path.startswith(("store:", "store/")):
        wanted = store_path[6:]
        _validate_store_path(wanted)
    # A five-level key with a display prefix is valid as a hint, never as
    # a six-level read. A literal store/ directory otherwise takes precedence.
    display_only = store_path.startswith("store:") or (
        store_path.startswith("store/") and store_path.count("/") == 5
    )
    if not display_only:
        path = _resolve_store_file(cwd, store_path)
        if path.is_file():
            return path
    raise MissingStoreRead(store_path, _suggestions(memory_store_dir(cwd), wanted))


def verify_retry(cwd: str, retry_from: str, selected: str) -> None:
    """Recheck the original miss and the current suggestion set without logging a second read."""
    try:
        resolve_read(cwd, retry_from)
    except MissingStoreRead as miss:
        if selected in miss.suggestions:
            return
        raise ValueError("Select a current same-project suggestion for retry_from") from None
    raise ValueError("retry_from still exists. Read it directly.")
