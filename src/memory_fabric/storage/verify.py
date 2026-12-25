"""Check evidence against the project tree and the selected memory store."""

from __future__ import annotations

import re
import subprocess
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from memory_fabric.frontmatter import FrontmatterError, dump_frontmatter, parse_frontmatter
from memory_fabric.locking import locked_file
from memory_fabric.paths import local_memory_dir, project_root
from memory_fabric.storage._shared import (
    _get_section_key,
    _is_ignored_local_memory_path,
    _iter_markdown_files,
    _validate_store_path,
)
from memory_fabric.storage.related import RelatedRepo, load_related_repos

_PATH_LINE_RE = re.compile(r"^(?P<path>.+):(?P<line>\d+)$")
_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_UNVERIFIABLE_PREFIXES = ("pr:", "issue:", "url:", "~/")
_STORE_PREFIX = ".ai-memory/memory-store/"
_VERIFY_STATUSES = {"broken-evidence", "stale-line"}


def _split_line(ref: str) -> tuple[str, int | None]:
    match = _PATH_LINE_RE.match(ref)
    return (match["path"], int(match["line"])) if match else (ref, None)


def _store_file(store_root: Path, ref: str) -> Path | None:
    if ref.startswith("/") or ref.endswith("/"):
        return None
    try:
        segments = _validate_store_path(ref.removesuffix(".md"))
        target = store_root.joinpath(*segments[:-1], f"{segments[-1]}.md").resolve()
        return target if target.is_relative_to(store_root) else None
    except (OSError, RuntimeError, ValueError):
        return None


def _classify_ref(ref: str, root: Path, store_root: Path) -> tuple[str, str]:
    ref = ref.strip()
    if ref.startswith("commit:"):
        return "commit", ref.removeprefix("commit:").strip()
    normalized = ref.replace("\\", "/")
    if normalized.startswith("repo:"):
        return "repo", normalized.removeprefix("repo:")
    if normalized.startswith(_UNVERIFIABLE_PREFIXES) or _URI_SCHEME_RE.match(ref):
        return "unverifiable", ref
    if normalized.startswith("store:"):
        return "store_ref", normalized.removeprefix("store:").strip()
    if normalized.startswith(_STORE_PREFIX):
        return "store_ref", normalized.removeprefix(_STORE_PREFIX)

    # Existing project paths take precedence over an implicit store citation.
    path, _ = _split_line(normalized)
    if "/" in path and not (root / path).exists():
        target = _store_file(store_root, path)
        if target is not None and (not path.endswith(".md") or target.is_file()):
            return "store_ref", normalized
    return "path", ref


def _check_path_ref(root: Path, ref: str, *, store_ref: bool) -> tuple[str | None, str | None]:
    """Return a broken target or a stale line as separate findings."""
    rel_path, line_no = _split_line(ref)
    target = _store_file(root, rel_path) if store_ref else root / rel_path
    if store_ref and (target is None or not target.is_file()):
        return f"store entry not found: {rel_path}", None
    if target is None or not target.exists():
        return f"file not found: {rel_path}", None
    if line_no is not None:
        with target.open("r", encoding="utf-8", errors="replace") as fh:
            line_count = sum(1 for _ in fh)
        if line_no > line_count:
            return None, f"{rel_path} has {line_count} lines, evidence cites line {line_no}"
    return None, None


def _check_commit_ref(root: Path, commit_hash: str) -> str | None:
    res = subprocess.run(
        ["git", "cat-file", "-e", commit_hash],
        cwd=root,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=5.0,
        check=False,
    )
    if res.returncode != 0:
        return f"commit not found: {commit_hash}"
    return None


def _check_repo_ref(repo: RelatedRepo, ref: str) -> tuple[str | None, str | None]:
    relative, _line = _split_line(ref)
    try:
        path = Path(relative)
        valid = (
            bool(relative)
            and not path.anchor
            and ":" not in relative
            and ".." not in path.parts
            and (repo.root / path).resolve().is_relative_to(repo.root)
        )
    except (OSError, ValueError, RuntimeError):
        valid = False
    prefix = f"repo:{repo.name}/"
    if not valid:
        return f"invalid related repository path: {prefix}{relative}", None
    problem, stale = _check_path_ref(repo.root, ref, store_ref=False)
    return (f"{prefix}{problem}" if problem else None, f"{prefix}{stale}" if stale else None)


def _check_ref(
    ref: str, root: Path, store_root: Path, related: dict[str, RelatedRepo]
) -> tuple[str | None, str | None] | None:
    """Return (problem, stale line), or None for intentionally skipped references."""
    kind, value = _classify_ref(ref, root, store_root)
    if kind == "unverifiable":
        return None
    if kind == "repo":
        name, separator, relative = value.partition("/")
        repo = related.get(name.casefold())
        if not separator or repo is None:
            return None
        return _check_repo_ref(repo, relative)
    if kind == "commit":
        return _check_commit_ref(root, value), None
    store_ref = kind == "store_ref"
    return _check_path_ref(store_root if store_ref else root, value, store_ref=store_ref)


def _update_review_status(path: Path, metadata: dict[str, Any], body: str, status: str) -> bool:
    old_status = str(metadata.get("review_status") or "")
    if old_status == status or (old_status and old_status not in _VERIFY_STATUSES):
        return False
    if status:
        metadata["review_status"] = status
    else:
        metadata.pop("review_status", None)
    path.write_text(dump_frontmatter(metadata, body), encoding="utf-8")
    return True


def verify_evidence(
    cwd: str, mark_broken: bool = True, memory_dir: Path | None = None
) -> dict[str, Any]:
    """Report broken targets, advisory stale lines, and skipped citations.

    Applying updates only verifier-owned review markers. The CLI defaults to a
    read-only check. A snapshot's store references resolve within that snapshot,
    while source files and commits always resolve against the project at cwd.
    """
    root = project_root(cwd)
    memory_dir = memory_dir if memory_dir is not None else local_memory_dir(cwd)
    store_root = (memory_dir / "memory-store").resolve()
    checked = 0
    coverage = dict(resolved=0, broken=0, skipped=0, untested=0)
    unreadable_files = 0
    apply_failed = False
    broken: list[dict[str, Any]] = []
    stale_lines: list[dict[str, Any]] = []
    marked: list[str] = []
    cleared: list[str] = []
    skipped: list[dict[str, str]] = []
    warnings: list[str] = []
    related = load_related_repos(root, warnings)

    for path in _iter_markdown_files(memory_dir):
        if _is_ignored_local_memory_path(memory_dir, path):
            continue
        key = _get_section_key(memory_dir, path)
        try:
            with locked_file(path) if mark_broken else nullcontext():
                metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
                evidence = metadata.get("evidence")
                refs = evidence if isinstance(evidence, list) else []
                checked += bool(refs)
                problems: list[str] = []
                advisory: list[str] = []
                incomplete = False
                for ref in refs:
                    try:
                        outcome = _check_ref(str(ref), root, store_root, related)
                    except (OSError, ValueError, subprocess.SubprocessError) as exc:
                        warnings.append(f"{key}: unable to verify reference: {exc}")
                        coverage["untested"] += 1
                        incomplete = True
                        continue
                    if outcome is None:
                        skipped.append({"key": key, "ref": str(ref)})
                        coverage["skipped"] += 1
                        incomplete = True
                        continue
                    problem, stale = outcome
                    if problem:
                        problems.append(problem)
                        coverage["broken"] += 1
                    else:
                        coverage["resolved"] += 1
                    if stale:
                        advisory.append(stale)
                if problems:
                    broken.append({"key": key, "path": str(path), "problems": problems})
                if advisory:
                    stale_lines.append({"key": key, "path": str(path), "problems": advisory})
                if mark_broken and (problems or not incomplete):
                    status = "broken-evidence" if problems else "stale-line" if advisory else ""
                    if _update_review_status(path, metadata, body, status):
                        if status == "broken-evidence":
                            marked.append(key)
                        elif not status:
                            cleared.append(key)
        except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
            unreadable_files += 1
            warnings.append(f"{path}: {exc}")
            apply_failed = apply_failed or (mark_broken and isinstance(exc, OSError))

    return {
        "checked_files": checked,
        "coverage": coverage,
        "unreadable_files": unreadable_files,
        "broken": broken,
        "stale_lines": stale_lines,
        "marked_broken": marked,
        "cleared": cleared,
        "skipped": skipped,
        "ok": not (broken or apply_failed),
        "warnings": warnings,
    }
