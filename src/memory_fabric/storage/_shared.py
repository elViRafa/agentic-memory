"""Low-level primitives shared by every storage submodule.

Path/section resolution, frontmatter schema migration, markdown file discovery,
token estimation, near-duplicate detection, and noise-path detection. No
submodule-specific logic lives here — if only one submodule needs it, it belongs
in that submodule instead.
"""

from __future__ import annotations

import os
import re
import stat
import sys
from collections.abc import Iterable
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from memory_fabric.contracts import StoreReference
from memory_fabric.frontmatter import FrontmatterError, dump_frontmatter, parse_frontmatter
from memory_fabric.paths import _IGNORED_LOCAL_MEMORY_DIRS as _IGNORED_LOCAL_MEMORY_DIRS
from memory_fabric.paths import (
    LOCAL_MEMORY_DIR,
    MEMORY_STORE_DIR,
    local_memory_dir,
    memory_store_dir,
)

FRAGMENT_MARKER = re.compile(
    r"^<!-- memory-fabric:([^\s]+)(?: \| [^\r\n]*?)? -->[ \t]*\r?$", re.MULTILINE
)

SECTION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
STORE_PATH_SEGMENT = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}  # contiguous 0-2 mapping

# Steering sections are hand-curated directives, not budget-competing memory:
# context assembly always loads them in full. Sections can opt in/out with a
# `role: steering` frontmatter field; these two canonical names are steering by
# default so stores created before the marker existed keep working.
STEERING_SECTIONS = frozenset({"framework-rules", "ubiquitous-language"})

# Current schema version for all Memory Fabric markdown files.
CURRENT_SCHEMA_VERSION = "1.3"

# Jaccard similarity threshold for near-duplicate detection during append.
# Lines with overlap ratio >= this threshold are treated as duplicates.
# Set via MEMORY_FABRIC_DEDUP_THRESHOLD env var (float 0.0-1.0, default 0.85).
_DEDUP_THRESHOLD_DEFAULT = 0.85

# Files whose diffs are noise, not knowledge: dependency lockfiles, vendored
# trees, build output, minified assets. Shared by finalize's diff budget and
# capture's commit filter so the two notions of "noise" cannot drift apart.
_DIFF_SKIP_BASENAMES = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "Cargo.lock",
        "go.sum",
        "composer.lock",
        "Gemfile.lock",
        "uv.lock",
    }
)
_DIFF_SKIP_SUFFIXES = (".min.js", ".min.css", ".map", ".snap", ".lock")
_DIFF_SKIP_DIRS = (
    "node_modules/",
    "dist/",
    "build/",
    "vendor/",
    ".venv/",
    "__pycache__/",
)


def _should_skip_diff_path(path: str) -> bool:
    p = path.replace("\\", "/")
    base = p.rsplit("/", 1)[-1]
    if base in _DIFF_SKIP_BASENAMES:
        return True
    if p.endswith(_DIFF_SKIP_SUFFIXES):
        return True
    return any(seg in p for seg in _DIFF_SKIP_DIRS)


def _validate_store_path(store_path: str) -> list[str]:
    """Validate a semantic store path like 'architecture/decisions/auth-service'.

    Returns a list of validated segments, or raises ValueError.
    """
    segments = store_path.split("/")
    if not segments or segments == [""]:
        raise ValueError("store_path must not be empty")
    if len(segments) > 5:
        raise ValueError("store_path must not exceed 5 levels of nesting")
    for seg in segments:
        if not STORE_PATH_SEGMENT.fullmatch(seg):
            raise ValueError(
                f"Invalid store_path segment '{seg}': "
                "must be lowercase alphanumeric, starting with a letter or digit, "
                "using only a-z, 0-9, hyphens, and underscores"
            )
    return segments


def _is_direct_memory_path(path: Path) -> bool:
    """Allow a mounted .ai-memory root, but no redirects beneath that root."""
    # On Windows resolve() can disagree with the original path during concurrent
    # creation. Inspect each existing component without following the link.
    try:
        if LOCAL_MEMORY_DIR not in path.parts:
            info = path.lstat()
            return path.resolve() == path and not (stat.S_ISREG(info.st_mode) and info.st_nlink > 1)
        start = path.parts.index(LOCAL_MEMORY_DIR) + 1
        current = Path(*path.parts[:start])
        for part in path.parts[start:]:
            current /= part
            info = current.lstat()
            if stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
                return False
            if stat.S_ISLNK(info.st_mode) or (
                sys.platform == "win32" and info.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
            ):
                return False
    except FileNotFoundError:
        # A new file or directory can be created beneath the checked parent.
        return True
    except (OSError, RuntimeError):
        return False
    return True


def _resolve_store_file(cwd: str, store_path: str) -> Path:
    """Resolve a semantic store path to an absolute filesystem path."""
    segments = _validate_store_path(store_path)
    filename = segments[-1] + ".md"
    dir_segments = segments[:-1]
    store_root = memory_store_dir(cwd)
    target_dir = store_root
    for seg in dir_segments:
        target_dir = target_dir / seg
    path = target_dir / filename
    if not _is_direct_memory_path(path):
        raise ValueError("Store path crosses a filesystem link")
    return path


def _store_reference(path: Path) -> StoreReference | None:
    """Build direct-read arguments from the actual file, never from frontmatter or a label."""
    for root in path.parents:
        if root.name == MEMORY_STORE_DIR and root.parent.name == LOCAL_MEMORY_DIR:
            store_path = _path_to_store_path(root, path)
            try:
                _validate_store_path(store_path)
            except ValueError:
                return None
            return {"cwd": str(root.parent.parent), "store_path": store_path}
    return None


def _path_to_store_path(store_root: Path, file_path: Path) -> str:
    """Convert an absolute file path inside memory-store/ to a store_path string."""
    relative = file_path.relative_to(store_root)
    parts = list(relative.parts)
    # Remove .md extension from last segment
    if parts and parts[-1].endswith(".md"):
        parts[-1] = parts[-1][:-3]
    return "/".join(parts)


# Passive commit captures are one file per commit (`episodic/commits/<date>/
# <short-hash>`, see storage/capture.py). Listing each one in
# memory-store/index.md would add a row per commit to a file every branch
# regenerates — turning the discovery index into the single largest churn
# surface in the repo — for no navigational gain, since the useful unit there is
# the day. They are listed once per day instead.
_COMMITS_STORE_PREFIX = "episodic/commits/"


def _has_broken_evidence(metadata: dict[str, Any]) -> bool:
    """Use only a structured marker, never a copied direct-read banner."""
    return metadata.get("evidence_pending_rebuild") is True or any(
        str(metadata.get(field) or "").strip().lower() == "broken-evidence"
        for field in ("review_status", "evidence_status")
    )


# Derived projection for readers using the existing SQLite status column only.
_CLOSED_WITHOUT_SUCCESSOR = "closed-without-successor"


def _retrieval_status(metadata: dict[str, Any]) -> str:
    """Project the verifier's exclusion into the existing ranking/index field."""
    if _has_broken_evidence(metadata):
        return "broken-evidence"
    if metadata.get("closed_at") and not str(metadata.get("superseded_by") or "").strip():
        return _CLOSED_WITHOUT_SUCCESSOR
    return str(metadata.get("review_status") or "")


def _preserve_exclusion(
    previous: dict[str, Any], metadata: dict[str, Any], warnings: list[str], *, withdrawn: bool
) -> None:
    """A rewrite is not evidence verification. Withdrawal requires an explicit empty list."""
    if not _has_broken_evidence(previous):
        return
    if withdrawn:
        metadata.pop("evidence_status", None)
        if metadata.get("review_status") == "broken-evidence":
            metadata.pop("review_status")
        warnings.append("Evidence withdrawn. The claim has not been verified.")
        return
    if str(metadata.get("review_status") or "").strip().lower() in {
        "",
        "stale-line",
        "broken-evidence",
    }:
        metadata["review_status"] = "broken-evidence"
    else:
        metadata["evidence_status"] = "broken-evidence"
    warnings.append("Evidence remains excluded pending verification.")


def _index_group_key(store_path: str) -> str | None:
    """The label a store path is listed under in `memory-store/index.md`, when it
    is grouped rather than listed on its own. Returns None for ordinary files.

    Shared by index regeneration and `doctor`'s index-consistency check so the
    two can never disagree about what the index is supposed to contain.
    """
    if not store_path.startswith(_COMMITS_STORE_PREFIX):
        return None
    parts = store_path.split("/")
    # episodic/commits/<date>/<short-hash> — the day directory, not a day file
    # (`episodic/commits/<date>`) and not a folded weekly summary.
    if len(parts) != 4:
        return None
    return "/".join(parts[:3]) + "/"


def _get_section_key(root: Path, path: Path) -> str:
    """Get the canonical section key relative to the root directory (live or candidate).

    Root-relative, unlike `context._section_key` which infers scope by scanning
    for literal ".ai-memory"/"memory-store" path segments — that heuristic doesn't
    hold for Dreaming's temp-dir candidate/snapshot roots, which need this instead.
    """
    store_root = root / "memory-store"
    if store_root.exists():
        try:
            path.relative_to(store_root)
            sp = _path_to_store_path(store_root, path)
            return f"store/{sp}"
        except ValueError:
            pass
    try:
        metadata, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        sec_name = metadata.get("section") or path.stem
    except (OSError, UnicodeDecodeError, FrontmatterError):
        sec_name = path.stem
    return f"local/{sec_name}"


def _section_path(cwd: str | Path, section: str) -> Path:
    if not SECTION_PATTERN.match(section):
        raise ValueError("section must contain only letters, numbers, underscores, and hyphens")
    return local_memory_dir(cwd) / f"{section}.md"


def _migrate_frontmatter(metadata: dict[str, Any], path: Path) -> dict[str, Any]:
    """Upgrade frontmatter from older schema versions to the current version.

    This is a forward-only migration that adds missing required fields with
    safe defaults. It does NOT rewrite the file — upgrades are applied in
    memory only, so old files continue to work without an explicit migration
    command. Re-writes happen naturally on the next write operation.

    Supported upgrades:
    - Any schema < 1.3: add missing required fields with safe defaults.
    """
    from memory_fabric.templates import now_iso  # avoid circular import at module level

    # Fields required since v1.3
    if "summary" not in metadata:
        metadata["summary"] = f"Memory section: {path.stem}."
    if "priority" not in metadata:
        metadata["priority"] = "medium"
    if "tags" not in metadata:
        metadata["tags"] = []
    if "last_updated" not in metadata:
        metadata["last_updated"] = now_iso()

    # Normalize priority to a valid value
    if metadata.get("priority") not in {"high", "medium", "low"}:
        metadata["priority"] = "medium"

    # Stamp the current schema version in memory (written on next save)
    metadata["schema_version"] = CURRENT_SCHEMA_VERSION

    return metadata


def _read_memory_path(
    path: Path, *, text: str | None = None
) -> tuple[str, dict[str, Any], str, str | None]:
    try:
        if text is None:
            text = path.read_text(encoding="utf-8")
        metadata, body = parse_frontmatter(text)
    except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
        return path.stem, {}, "", f"{path}: {exc}"
    # Apply schema migration transparently on every read (no file write).
    metadata = _migrate_frontmatter(metadata, path)
    section = str(metadata.get("section") or path.stem)
    return section, metadata, body, None


def _safe_parse_for_sort(path: Path) -> tuple[dict[str, Any], str, str | None]:
    try:
        metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        return metadata, body, None
    except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
        return {}, "", str(exc)


def _walk_memory_files(
    memory_dir: Path, *, errors: list[str] | None = None
) -> Iterable[tuple[str, os.DirEntry[str]]]:
    """Prune ignored and redirected trees before descent on index and scan paths."""
    pending = [(str(memory_dir), "")]
    while pending:
        directory, relative_dir = pending.pop()
        prefix = f"{relative_dir}/" if relative_dir else ""
        is_store_root = os.path.normcase(relative_dir) == "memory-store"
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if os.path.normcase(entry.name) in _IGNORED_LOCAL_MEMORY_DIRS:
                        continue
                    try:
                        if entry.is_symlink() or (
                            sys.platform == "win32"
                            and entry.stat(follow_symlinks=False).st_reparse_tag
                            == stat.IO_REPARSE_TAG_MOUNT_POINT
                        ):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if not is_store_root or os.path.normcase(entry.name) != "reviews":
                                pending.append((entry.path, prefix + entry.name))
                        elif os.path.normcase(entry.name) != "consolidated_memory.md" and fnmatch(
                            entry.name, "*.md"
                        ):
                            if not entry.is_file(follow_symlinks=False):
                                continue
                            if (
                                not relative_dir
                                and os.path.normcase(entry.name) == "reviews.md"
                                and (
                                    not _is_direct_memory_path(Path(entry.path))
                                    or _is_generated_review_map(memory_dir, Path(entry.path))
                                )
                            ):
                                continue
                            yield prefix + entry.name, entry
                    except OSError as exc:
                        if errors is not None:
                            errors.append(f"Could not inspect {entry.path}: {exc}")
        except OSError as exc:
            if errors is not None:
                errors.append(f"Could not enumerate {directory}: {exc}")


def _searchable_paths(root: Path) -> Iterable[Path]:
    """Stream eligible names. Recheck file links before reading a body."""
    for relpath, entry in _walk_memory_files(root):
        if os.path.normcase(relpath) != os.path.normcase("memory-store/index.md"):
            yield Path(entry.path)


def _iter_markdown_files(root: Path) -> Iterable[Path]:
    if not root.exists():
        return []
    return sorted(path for path in root.rglob("*.md") if path.is_file())


def _is_generated_review_map(memory_dir: Path, path: Path) -> bool:
    return path == memory_dir / "reviews.md" and _is_generated_file(path)


def _is_ignored_local_memory_path(
    memory_dir: Path, path: Path, *, include_legacy_reviews: bool = False
) -> bool:
    try:
        relative_parts = tuple(os.path.normcase(p) for p in path.relative_to(memory_dir).parts)
    except ValueError:
        return False
    if os.path.normcase(path.name) == "consolidated_memory.md":
        return True
    return bool(_IGNORED_LOCAL_MEMORY_DIRS.intersection(relative_parts)) or (
        not include_legacy_reviews
        and (
            relative_parts[:2] == ("memory-store", "reviews")
            or _is_generated_review_map(memory_dir, path)
        )
    )


def _is_generated_store_index(memory_dir: Path, path: Path) -> bool:
    return path == memory_dir / "memory-store" / "index.md"


def _is_searchable_memory_path(memory_dir: Path, path: Path) -> bool:
    """True for memory files that should appear in search / ranking corpora.

    Excludes ignored trees (``candidates/``, ``snapshots/``, ``private/``,
    ``evals/``) and the generated ``memory-store/index.md`` ToC, which
    otherwise pollutes keyword hits with its own table of contents.
    """
    if _is_ignored_local_memory_path(memory_dir, path):
        return False
    return not _is_generated_store_index(memory_dir, path)


def _is_store_path(memory_dir: Path, path: Path) -> bool:
    """Check if a path is inside the memory-store/ subdirectory."""
    store_root = memory_dir / "memory-store"
    try:
        path.relative_to(store_root)
        return True
    except ValueError:
        return False


def _is_generated_file(path: Path) -> bool:
    """True for files whose frontmatter marks them `generated: true`.

    Generated files are derived views (root maps, discovery indexes): Dreaming
    rebuilds them from the store, so they are excluded from consolidation
    payloads, LLM summarization, staleness marking, and rewrite tasks.
    """
    try:
        metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, FrontmatterError):
        return False
    return bool(metadata.get("generated"))


def _is_steering_file(path: Path) -> bool:
    """Check whether a section file is a steering directive (always loaded).

    An explicit `role:` frontmatter field wins; without one, the canonical
    STEERING_SECTIONS names are steering by default.
    """
    try:
        metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, FrontmatterError):
        return path.stem in STEERING_SECTIONS
    role = str(metadata.get("role") or "").strip().lower()
    if role:
        return role == "steering"
    return path.stem in STEERING_SECTIONS


def _steering_routing_flags(path: Path) -> tuple[bool, bool]:
    """Effective ``(sync, context)`` routing flags for a steering section file.

    Both keys are optional booleans in the file's frontmatter (v1.1):

    - ``sync``: include the directive in the per-tool files generated by
      ``sync-agents``. Defaults to True.
    - ``context``: inject the directive as Tier 0 into ``read_combined_context``.
      Defaults to True only for the canonical ``STEERING_SECTIONS`` names
      (preserves v1.0.0 behavior); False for every other steering section,
      because file-reading agents already receive the synced copy and
      double-injection wastes context.

    Non-boolean values fall back to the defaults here (``doctor`` reports them
    as errors); routing must stay predictable even on a malformed file.
    """
    try:
        metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, FrontmatterError):
        metadata = {}
    sync_value = metadata.get("sync")
    sync = sync_value if isinstance(sync_value, bool) else True
    context_value = metadata.get("context")
    context = context_value if isinstance(context_value, bool) else path.stem in STEERING_SECTIONS
    return sync, context


def _steering_sync_enabled(path: Path) -> bool:
    """Whether a steering section participates in `sync-agents` output."""
    return _steering_routing_flags(path)[0]


def _steering_context_enabled(path: Path) -> bool:
    """Whether a steering section is injected as Tier 0 context."""
    return _steering_routing_flags(path)[1]


def estimate_tokens(text: str) -> int:
    """Estimate the number of tokens in a string.

    Uses a chars/4 heuristic (standard for most Latin-alphabet LLM tokenizers).
    For very short strings that tend to be code/symbols, uses chars/3 to avoid
    undercounting. This is still a heuristic — for exact counts, use tiktoken.
    """
    if not text:
        return 0
    if len(text) < 100:
        return max(1, len(text) // 3)
    return max(1, len(text) // 4)


def _write_markdown_if_changed(
    path: Path,
    metadata: dict[str, Any],
    body: str,
    volatile_keys: tuple[str, ...] = ("last_updated",),
) -> bool:
    """Write a frontmatter+body markdown file only when it semantically changed.

    Regenerated views (index.md, memory-store/index.md, consolidated memory)
    are rebuilt on every Dream. Stamping a fresh ``last_updated`` onto
    byte-identical content marks the file as an affected change, dirties the
    git tree right after every commit (post-commit hook loop, P-15), and
    inflates the eval's churn ratio. When the only difference is in
    ``volatile_keys``, the existing file — and its original timestamp — is
    left untouched.

    Returns True when the file was (re)written.
    """
    if path.exists():
        try:
            old_meta, old_body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            old_meta = None
            old_body = ""
        if old_meta is not None:
            old_cmp = {k: v for k, v in old_meta.items() if k not in volatile_keys}
            new_cmp = {k: v for k, v in metadata.items() if k not in volatile_keys}
            # dump_frontmatter writes `---\n\n<body>` but parse_frontmatter keeps
            # the separator blank line in the returned body — compare modulo
            # leading/trailing newlines or the guard never matches its own output.
            if old_cmp == new_cmp and old_body.strip("\n") == body.strip("\n"):
                return False
    path.write_text(dump_frontmatter(metadata, body), encoding="utf-8")
    return True


def _jaccard_similar(line_a: str, line_b: str, threshold: float | None = None) -> bool:
    """Return True if two strings are semantically near-duplicates.

    Computes the Jaccard similarity of their word sets (intersection / union).
    Requires no embeddings or external libraries — pure standard library.

    Examples where exact matching would fail but this catches the duplicate:
      - "Added auth middleware"  vs  "Auth middleware added to route handlers"
      - "We use PostgreSQL"      vs  "PostgreSQL is the database of choice"

    Requires at least 3 significant words in each string to avoid false
    positives on very short content like numbered bullet items.
    """
    if threshold is None:
        try:
            threshold = float(os.environ.get("MEMORY_FABRIC_DEDUP_THRESHOLD", ""))
        except (ValueError, TypeError):
            threshold = _DEDUP_THRESHOLD_DEFAULT

    # Tokenize into a set of lowercase words (strip punctuation, require len > 2)
    def _words(text: str) -> set[str]:
        return {w.strip(".,;:!?\"'()[]{}") for w in text.lower().split() if len(w) > 2}

    words_a = _words(line_a)
    words_b = _words(line_b)
    # Require at least 3 meaningful words in BOTH strings before applying Jaccard.
    # Short strings like "Bullet 2" only yield 1 word ("bullet"), making them
    # prone to spurious matches.
    if len(words_a) < 3 or len(words_b) < 3:
        return False
    intersection = words_a & words_b
    union = words_a | words_b
    if not union:
        return False
    return len(intersection) / len(union) >= threshold
