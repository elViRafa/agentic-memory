"""Maintain and apply the Dream candidate store."""

from __future__ import annotations

import difflib
import re
import shutil
import tempfile
from pathlib import Path

from memory_fabric.contracts import DreamConsolidation, DreamRewriteTask
from memory_fabric.frontmatter import FrontmatterError, dump_frontmatter, parse_frontmatter
from memory_fabric.locking import locked_file
from memory_fabric.storage._shared import (
    _get_section_key,
    _is_generated_file,
    _is_ignored_local_memory_path,
    _iter_markdown_files,
)


def _create_candidate_store(memory_dir: Path, snapshot: str) -> Path:
    source = memory_dir / "snapshots" / snapshot
    if not source.exists():
        raise FileNotFoundError(f"Snapshot not found: {snapshot}")

    candidates_dir = memory_dir / "candidates"
    candidates_dir.mkdir(parents=True, exist_ok=True)
    candidate_root = Path(tempfile.mkdtemp(prefix=f"{snapshot}-", dir=str(candidates_dir)))
    for path in _iter_markdown_files(source):
        relative = path.relative_to(source)
        target = candidate_root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return candidate_root


def _consolidate_candidate_memory(candidate_root: Path) -> DreamConsolidation:
    seen: dict[str, tuple[str, int]] = {}
    files_touched: list[str] = []
    duplicates_found = 0
    lines_removed = 0
    warnings: list[str] = []

    for path in sorted(
        path for path in _iter_markdown_files(candidate_root) if path.name != "index.md"
    ):
        if _is_ignored_local_memory_path(candidate_root, path):
            continue
        if _is_generated_file(path):
            continue  # derived views are rebuilt from the store, not deduped
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
            # A single malformed memory file (hand-edited, BOM, etc.) must not
            # take down the whole Dream cycle — skip it and surface a warning
            # instead, matching how _is_generated_file/_is_steering_file
            # already treat unparsable files as non-fatal.
            warnings.append(
                f"Skipped {path.relative_to(candidate_root)} during consolidation: {exc}"
            )
            continue
        original_lines = body.splitlines()
        deduped_lines: list[str] = []
        removed_this_file = 0

        for line_number, line in enumerate(original_lines, start=1):
            normalized = _normalize_dedupe_line(line)
            if not normalized:
                deduped_lines.append(line)
                continue
            if normalized in seen:
                duplicates_found += 1
                lines_removed += 1
                removed_this_file += 1
                continue
            seen[normalized] = (str(path.relative_to(candidate_root)), line_number)
            deduped_lines.append(line)

        if removed_this_file:
            path.write_text(
                dump_frontmatter(metadata, "\n".join(deduped_lines) + "\n"), encoding="utf-8"
            )
            files_touched.append(str(path.relative_to(candidate_root)))

    return {
        "duplicates_found": duplicates_found,
        "lines_removed": lines_removed,
        "files_touched": sorted(files_touched),
        "warnings": warnings,
    }


def _normalize_dedupe_line(line: str) -> str | None:
    stripped = line.strip()
    if not stripped:
        return None
    if stripped.startswith("#"):
        return None
    cleaned = re.sub(r"^[-*+]\s+", "", stripped)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    if len(cleaned) < 24:
        return None
    return cleaned


def _is_view_relative(relative: str, root: Path) -> bool:
    """True for generated indexes / maps / consolidated dumps (not store facts)."""
    from memory_fabric.templates import GENERATED_MAP_SECTIONS

    norm = str(relative).replace("\\", "/")
    if norm in {"index.md", "consolidated_memory.md", "memory-store/index.md"}:
        return True
    if "/" not in norm and Path(norm).stem in GENERATED_MAP_SECTIONS:
        return True
    path = root / relative
    return bool(path.exists() and _is_generated_file(path))


def _is_view_only_delta(
    affected_files: list[str],
    *,
    compiled_changed: bool,
    candidate_root: Path,
) -> bool:
    """True when the candidate only rewrote generated views / pack surface."""
    if not affected_files and not compiled_changed:
        return True
    return not affected_files or all(
        _is_view_relative(rel, candidate_root) for rel in affected_files
    )


def _diff_memory_roots(before_root: Path, after_root: Path) -> tuple[str, list[str]]:
    relative_paths = sorted(
        set(_relative_markdown_paths(before_root, ignore_local_paths=True))
        | set(_relative_markdown_paths(after_root, ignore_local_paths=False))
    )
    patch_fragments: list[str] = []
    changed: list[str] = []

    for relative in relative_paths:
        before_path = before_root / relative
        after_path = after_root / relative
        before_text = before_path.read_text(encoding="utf-8") if before_path.exists() else ""
        after_text = after_path.read_text(encoding="utf-8") if after_path.exists() else ""
        if before_text == after_text:
            continue
        changed.append(str(relative))
        patch_fragments.append(
            "".join(
                difflib.unified_diff(
                    before_text.splitlines(keepends=True),
                    after_text.splitlines(keepends=True),
                    fromfile=str(before_path),
                    tofile=str(after_path),
                )
            )
        )

    return "".join(patch_fragments), changed


def _relative_markdown_paths(root: Path, ignore_local_paths: bool = False) -> set[Path]:
    if not root.exists():
        return set()
    paths: set[Path] = set()
    for path in _iter_markdown_files(root):
        if _is_ignored_local_memory_path(root, path):
            continue
        paths.add(path.relative_to(root))
    return paths


def _prune_empty_dirs(directory: Path, stop_at: Path) -> None:
    """Remove directories an apply just emptied, innermost first.

    Applying a candidate deletes files but knows nothing about directories, so a
    commit-capture day folder whose records were all folded into a weekly summary
    would linger as an empty `episodic/commits/<date>/`. Stops at the first
    directory that still holds anything (a `.gitkeep` counts, which is what keeps
    the scaffolded store categories intact) and never removes `stop_at` itself.
    """
    current = directory
    while current != stop_at and current.is_relative_to(stop_at):
        try:
            if any(current.iterdir()):
                return
            current.rmdir()
        except OSError:
            return
        current = current.parent


def _apply_candidate_to_live(
    memory_dir: Path, candidate_root: Path, affected_files: list[str]
) -> None:
    for relative_text in affected_files:
        relative = Path(relative_text)
        source = candidate_root / relative
        target = memory_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.exists():
            with locked_file(target):
                shutil.copy2(source, target)
            continue
        if target.exists():
            with locked_file(target):
                target.unlink()
            _prune_empty_dirs(target.parent, stop_at=memory_dir)

    # Also promote consolidated_memory.md if it exists in candidate_root
    source_compiled = candidate_root / "consolidated_memory.md"
    target_compiled = memory_dir / "consolidated_memory.md"
    if source_compiled.exists():
        target_compiled.parent.mkdir(parents=True, exist_ok=True)
        with locked_file(target_compiled):
            shutil.copy2(source_compiled, target_compiled)


def _build_rewrite_tasks(candidate_root: Path, max_rewrite_tasks: int) -> list[DreamRewriteTask]:
    tasks: list[DreamRewriteTask] = []
    for path in sorted(
        path for path in _iter_markdown_files(candidate_root) if path.name != "index.md"
    ):
        if _is_ignored_local_memory_path(candidate_root, path):
            continue
        if _is_generated_file(path):
            continue  # maps are regenerated, never rewritten by agents
        try:
            _metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue  # unparsable file — surfaced earlier in consolidation warnings
        section = _get_section_key(candidate_root, path)
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        if len(lines) < 5:
            reason = "Section is short and may benefit from enrichment with concrete details."
        elif len(lines) > 80:
            reason = "Section is long and may benefit from compression and clearer structure."
        else:
            continue
        tasks.append(
            {
                "section": section,
                "reason": reason,
                "instruction": (
                    f"Rewrite section `{section}` to preserve factual content while improving clarity, "
                    "removing repetition, and keeping frontmatter unchanged. Return a unified diff patch."
                ),
            }
        )
        if len(tasks) >= max_rewrite_tasks:
            break
    return tasks
