"""CRUD for the semantic `memory-store/` tree (as opposed to flat `.ai-memory/*.md` sections)."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

from memory_fabric.contracts import (
    StoreEntry,
    StoreListResult,
    StoreReadResult,
    StoreWriteResult,
    WriteMode,
    WriteResult,
)
from memory_fabric.frontmatter import FrontmatterError, dump_frontmatter, parse_frontmatter
from memory_fabric.locking import locked_file
from memory_fabric.paths import local_memory_dir, memory_store_dir
from memory_fabric.security import redact_secrets
from memory_fabric.storage._read_recovery import MissingStoreRead, resolve_read, verify_retry
from memory_fabric.storage._shared import (
    PRIORITY_ORDER,
    _has_broken_evidence,
    _is_ignored_local_memory_path,
    _path_to_store_path,
    _resolve_store_file,
    estimate_tokens,
)
from memory_fabric.storage.close import (
    body_claims_superseded_without_field,
    can_close,
    can_close_by_valid_time,
    close_store_file,
    ensure_valid_from,
    live_posture_body,
    parse_supersedes_paths,
    role_for_store_path,
)
from memory_fabric.storage.hygiene import (
    demote_sibling_next_session_files,
    high_priority_inflation,
    is_handoff_path,
    is_posture_path,
    is_weak_summary,
    looks_complete_path,
    looks_resolved_text,
    store_priority_counts,
    update_handoff_slot,
)
from memory_fabric.storage.ranking import is_commit_capture
from memory_fabric.templates import now_iso

_MAP_REGEN_DEBOUNCE_SEC = 2.0
_last_map_regen: dict[str, float] = {}


def _derive_summary(title: str, body: str) -> str:
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("```"):
            continue
        sentence = stripped.split(". ")[0].strip().rstrip(".")
        if len(sentence) >= 24:
            return sentence[:200]
    if title:
        return f"{title} — project memory entry."
    return "Project memory entry."


def _maybe_regen_map(cwd: str, store_path: str) -> None:
    flag = (os.environ.get("MEMORY_FABRIC_MAP_AUTOREGEN") or "1").strip().lower()
    if flag in {"0", "false", "no"}:
        return
    category = store_path.strip("/").split("/")[0]
    if not category:
        return
    key = f"{cwd}:{category}"
    now = time.monotonic()
    if now - _last_map_regen.get(key, 0.0) < _MAP_REGEN_DEBOUNCE_SEC:
        return
    _last_map_regen[key] = now
    try:
        from memory_fabric.storage.maps import regenerate_category_map

        regenerate_category_map(local_memory_dir(cwd), category)
    except (OSError, ValueError, TypeError):
        # Map regen is advisory on the write path; a failure must not roll back
        # the store write that already succeeded.
        return


def write_memory_store(
    cwd: str,
    store_path: str,
    content: str,
    title: str = "",
    tags: list[str] | None = None,
    priority: str | None = None,
    mode: WriteMode = "replace",
    evidence: list[str] | None = None,
    supersedes: list[str] | None = None,
    close_kind: str = "update",
) -> StoreWriteResult:
    """Write a memory file to a semantic store path.

    Args:
        priority: ``high``/``medium``/``low``. When omitted, an existing file
                  keeps its current priority (same contract as ``tags`` and
                  ``title``); new files default to ``medium``.
        evidence: Optional list of citation refs this memory depends on, e.g.
                  ``"src/auth.py"``, ``"src/auth.py:42"``, or ``"commit:<hash>"``.
                  ``ai-memory verify`` checks these still resolve and flags the
                  memory when they don't — the mechanism that lets rot be
                  caught by a machine instead of a human noticing years later.
        supersedes: Optional store paths this write closes. Also accepted as a
                    leading ``supersedes: path`` line in *content*. Closes only
                    when this writer is at least as entrenched as the target.
        close_kind: ``update`` (world changed) or ``revision`` (earlier record
                    was wrong). Stored on the closed file.
    """
    if mode not in {"append", "replace"}:
        raise ValueError("mode must be 'append' or 'replace'")
    if priority is not None and priority not in {"high", "medium", "low"}:
        raise ValueError("priority must be 'high', 'medium', or 'low'")
    kind = (close_kind or "update").strip().lower()
    if kind not in {"update", "revision"}:
        raise ValueError("close_kind must be 'update' or 'revision'")

    path = _resolve_store_file(cwd, store_path)
    store_root = memory_store_dir(cwd)
    store_path = _path_to_store_path(store_root, path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with locked_file(path):
        recovery_warning: str | None = None
        previous_metadata: dict | None = None
        needs_fresh_metadata = not path.exists()
        if path.exists():
            try:
                metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
                if mode == "append":
                    # Can't safely merge into content we can't read — refuse
                    # loudly instead of silently dropping whatever is there.
                    raise ValueError(
                        f"Cannot append to {store_path}: existing file is unreadable ({exc}). "
                        "Use mode='replace' to overwrite it."
                    ) from exc
                # replace mode: the caller's intent is to overwrite anyway, so
                # a corrupted existing file must not block that — start fresh,
                # same as the "file does not exist" branch below.
                needs_fresh_metadata = True
                body = ""
                recovery_warning = (
                    f"Existing {store_path} could not be read ({exc}) and was fully replaced."
                )
            else:
                previous_metadata = dict(metadata)
                if mode == "replace":
                    # Reset derived state. Guard previously broken citations below,
                    # after merging all incoming metadata.
                    metadata.pop("review_status", None)

        if needs_fresh_metadata:
            display_title = title or store_path.split("/")[-1].replace("-", " ").title()
            metadata = {
                "store_path": store_path,
                "title": display_title,
                "summary": f"Memory: {display_title}.",
                "priority": priority or "medium",
                "tags": tags or [],
                "schema_version": "1.3",
            }
            body = ""

        # Check if the input content starts with frontmatter, and extract it
        input_body = content
        incoming_priority = priority is not None
        if content.lstrip().startswith("---"):
            try:
                input_meta, parsed_body = parse_frontmatter(content)
                input_body = parsed_body
                incoming_priority = incoming_priority or "priority" in input_meta
                for k, v in input_meta.items():
                    if k not in {"store_path", "last_updated", "schema_version"}:
                        metadata[k] = v
            except FrontmatterError:
                pass  # content merely starts with "---"; treat it as plain body text

        redacted, redactions = redact_secrets(input_body)
        warnings: list[str] = (
            ["Detected and redacted secrets before writing memory."] if redactions else []
        )
        if recovery_warning:
            warnings.append(recovery_warning)

        # Update metadata
        metadata["store_path"] = store_path
        metadata["last_updated"] = now_iso()
        metadata = ensure_valid_from(metadata)
        if title:
            metadata["title"] = title
        if tags is not None:
            metadata["tags"] = tags
        if priority is not None:
            metadata["priority"] = priority
        metadata.setdefault("priority", "medium")
        explicit_role = str(metadata.get("role") or "")
        if is_handoff_path(store_path, role=explicit_role):
            metadata["role"] = "handoff"
            # A new top-level handoff gets the category's default lane. Older
            # handoffs without a lane still need an explicit closure decision.
            lane = metadata.get("lane")
            has_lane = isinstance(lane, str) and bool(lane.strip())
            if needs_fresh_metadata and store_path.count("/") == 1 and not has_lane:
                metadata["lane"] = "default"
        exempt = explicit_role.strip().lower() == "steering" or is_posture_path(
            store_path, role=explicit_role
        )
        ephemeral = looks_complete_path(store_path) or store_path.startswith("episodic/")
        if (
            not exempt
            and ephemeral
            and not incoming_priority
            and metadata.get("priority") == "high"
        ):
            metadata["priority"] = "medium"
            warnings.append(f"{store_path} inherited high priority; stored as priority=medium.")
        elif (
            needs_fresh_metadata
            and not exempt
            and not ephemeral
            and metadata.get("priority") == "high"
            and (
                looks_resolved_text(redacted)
                or looks_resolved_text(str(metadata.get("summary") or ""))
            )
        ):
            metadata["priority"] = "low"
            warnings.append(
                f"{store_path} reads as resolved/historical; stored as priority=low "
                "instead of high."
            )
        # Metadata-only appends leave the existing body and review state intact.
        if (mode == "replace" or redacted.strip()) and (
            str(metadata.get("review_status") or "").strip().lower() == "stale"
        ):
            metadata.pop("review_status", None)
        if evidence is not None:
            metadata["evidence"] = evidence
        # Rewriting prose or tags cannot establish that citations now resolve.
        # Keep the verifier's exclusion until a complete check or explicit removal.
        if (
            previous_metadata
            and _has_broken_evidence(previous_metadata)
            and previous_metadata.get("evidence")
            and metadata.get("evidence") != []
        ):
            metadata["review_status"] = "broken-evidence"
            warnings.append("Evidence remains excluded pending verification.")
        # Honour supersedes: in content frontmatter when the caller embedded it.
        raw = metadata.pop("supersedes", None)
        if supersedes is None and raw is not None:
            if isinstance(raw, list):
                supersedes = [str(x) for x in raw]
            elif raw:
                supersedes = [str(raw)]

        changed = True
        if mode == "replace":
            new_body = redacted.strip() + "\n"
        else:
            clean_existing = body.rstrip()
            clean_new = redacted.strip()

            if clean_existing and clean_new:
                existing_lines = {
                    line.strip().lower() for line in clean_existing.splitlines() if line.strip()
                }
                existing_normalized = {
                    re.sub(r"^[-*+]\s+", "", line).strip() for line in existing_lines
                }

                new_lines = clean_new.splitlines()
                filtered_lines = []
                for line in new_lines:
                    stripped = line.strip()
                    if not stripped:
                        filtered_lines.append(line)
                        continue
                    norm_line = re.sub(r"^[-*+]\s+", "", stripped).strip().lower()
                    if norm_line in existing_normalized or stripped.lower() in existing_lines:
                        continue
                    filtered_lines.append(line)

                clean_new = "\n".join(filtered_lines).strip()

            if clean_existing and clean_new:
                new_body = clean_existing + "\n\n" + clean_new + "\n"
            elif clean_new:
                new_body = clean_new + "\n"
            elif clean_existing:
                new_body = clean_existing + "\n"
                changed = False
                warnings.append("No new unique memory content was appended (duplicates filtered).")
            else:
                new_body = ""
                changed = False

        if not changed and previous_metadata is not None:
            # An append can update metadata without adding new body lines.
            changed = {
                **metadata,
                "last_updated": previous_metadata.get("last_updated"),
            } != previous_metadata
        if changed:
            first_line = new_body.strip().split("\n")[0].strip() if new_body.strip() else ""
            heading = first_line.lstrip("#").strip()
            current_summary = str(metadata.get("summary") or "")
            display_title = str(metadata.get("title") or title or "")
            if is_weak_summary(current_summary, display_title, heading) or (
                title and is_weak_summary(title, display_title, heading)
            ):
                metadata["summary"] = _derive_summary(display_title, new_body)
            elif title and is_weak_summary(current_summary, title, heading):
                metadata["summary"] = _derive_summary(title, new_body)

            path.write_text(dump_frontmatter(metadata, new_body), encoding="utf-8")

    writer_role = role_for_store_path(store_path, role=str(metadata.get("role") or "") or None)
    named_closes = parse_supersedes_paths(redacted if changed else content, explicit=supersedes)
    if named_closes and path.is_file():
        for target in named_closes:
            if target == store_path:
                continue
            try:
                target_path = _resolve_store_file(cwd, target)
            except (ValueError, OSError, RuntimeError):
                warnings.append("Skipped unsafe supersedes target.")
                continue
            target_role = "other"
            target_meta: dict = {}
            if target_path.is_file():
                try:
                    target_meta, _ = parse_frontmatter(target_path.read_text(encoding="utf-8"))
                    target_role = role_for_store_path(
                        target, role=str(target_meta.get("role") or "") or None
                    )
                except (OSError, UnicodeDecodeError, FrontmatterError):
                    target_role = role_for_store_path(target)
            else:
                target_role = role_for_store_path(target)
            if not can_close(writer_role, target_role):
                warnings.append(
                    f"Refused to close `{target}` ({target_role}) from `{store_path}` "
                    f"({writer_role}): writer is less entrenched. Recorded as a "
                    "contradiction candidate instead."
                )
                continue
            if not can_close_by_valid_time(metadata, target_meta):
                warnings.append(
                    f"Refused to close `{target}` from `{store_path}`: writer "
                    "`valid_from` is earlier than the target's (backfill cannot "
                    "close a later claim)."
                )
                continue
            if close_store_file(
                store_root,
                target,
                successor=store_path,
                close_kind=kind,
                demote=target_role == "handoff",
                writer_metadata=metadata,
            ):
                warnings.append(
                    f"Closed `{target}` with superseded_by: {store_path} (close_kind={kind})."
                )
            else:
                warnings.append(f"Could not close `{target}` (file missing or already closed).")
    elif changed and body_claims_superseded_without_field(metadata, redacted):
        warnings.append(
            f"`{store_path}` says a memory was superseded in prose but has no "
            "`supersedes:` field — queue it for review; nothing was closed."
        )

    closed_handoffs: list[str] = []
    if path.is_file() and writer_role == "handoff":
        closed_handoffs, open_unscoped = update_handoff_slot(
            store_root, store_path, explicit=bool(named_closes or supersedes), close_kind=kind
        )
        if closed_handoffs:
            warnings.append(
                f"Closed prior handoff(s) in the same lane: {', '.join(closed_handoffs)}."
            )
        if open_unscoped:
            sample = ", ".join(open_unscoped[:5])
            extra = f" (+{len(open_unscoped) - 5} more)" if len(open_unscoped) > 5 else ""
            warnings.append(
                f"Unscoped open handoff(s): {sample}{extra}. Name exact paths with supersedes."
            )

    if changed and is_posture_path(store_path, role=str(metadata.get("role") or "") or None):
        keep_paths: list[str] = []
        try:
            _meta, written_body = parse_frontmatter(path.read_text(encoding="utf-8"))
            _packed, keep_paths = live_posture_body(written_body)
        except (OSError, UnicodeDecodeError, FrontmatterError):
            _packed, keep_paths = live_posture_body(redacted)
        demoted = demote_sibling_next_session_files(store_root, store_path, keep_paths=keep_paths)
        if demoted:
            sample = ", ".join(demoted[:5])
            extra = f" (+{len(demoted) - 5} more)" if len(demoted) > 5 else ""
            warnings.append(
                f"Demoted sibling next-session files to low with "
                f"superseded_by: {store_path}: {sample}{extra}."
            )
    if changed and str(metadata.get("priority")) == "high":
        high, total = store_priority_counts(store_root)
        if high_priority_inflation(high, total):
            warnings.append(
                f"{high}/{total} store files are already priority=high; "
                "further high writes stop discriminating in retrieval. "
                "Use medium unless this is a live constraint."
            )
    if closed_handoffs:
        _last_map_regen.pop(f"{cwd}:{store_path.split('/', 1)[0]}", None)
    # A passive commit capture must leave only its per-commit note for Git.
    # Dreaming refreshes the shared episodic map separately.
    passive_capture = metadata.get("source") == "passive-capture" and is_commit_capture(store_path)
    if (changed or closed_handoffs) and not passive_capture:
        _maybe_regen_map(cwd, store_path)

    return {
        "changed": changed,
        "path": str(path.resolve()),
        "store_path": store_path,
        "redactions": redactions,
        "warnings": warnings,
    }


def read_memory_store(
    cwd: str,
    store_path: str,
    max_tokens: int = 8000,
    *,
    retry_from: str | None = None,
) -> StoreReadResult:
    """Read exactly the requested note, optionally verifying a selected replacement."""
    from memory_fabric.diary.instrument import record_store_read

    try:
        if retry_from is not None:
            verify_retry(cwd, retry_from, store_path)
        path = resolve_read(cwd, store_path)
        result = _read_store_file(path, store_path, max_tokens)
    except (OSError, ValueError, RuntimeError) as exc:
        record_store_read(cwd, failed=True, missing=isinstance(exc, MissingStoreRead))
        raise
    record_store_read(cwd, recovered=retry_from is not None)
    return result


def _read_store_file(path: Path, store_path: str, max_tokens: int) -> StoreReadResult:
    warnings: list[str] = []
    metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    from memory_fabric.storage.close import closed_by_line, is_closed_metadata

    close_banner = closed_by_line(metadata)
    if close_banner:
        body = f"{close_banner}\n\n{body.lstrip()}"
        warnings.append(close_banner.rstrip("."))
    text = dump_frontmatter(metadata, body)
    truncated = False
    if estimate_tokens(text) > max_tokens:
        summary = str(metadata.get("summary") or "No summary available.")
        prefix = f"{close_banner}\n" if close_banner else ""
        text = (
            f"{prefix}Store file `{store_path}` omitted because it exceeded the token budget.\n"
            f"Summary: {summary}\n"
        )
        truncated = True
        warnings.append("Store file exceeded token budget; returned summary only.")
    elif is_closed_metadata(metadata) and not close_banner:
        warnings.append("File is closed but has no successor pointer.")

    return {
        "store_path": store_path,
        "path": str(path.resolve()),
        "text": text,
        "metadata": metadata,
        "truncated": truncated,
        "warnings": warnings,
    }


def list_memory_store(
    cwd: str,
    prefix: str = "",
    tags: list[str] | None = None,
    max_results: int = 50,
) -> StoreListResult:
    """List files in the memory store, optionally filtered by prefix and/or tags."""
    store_root = memory_store_dir(cwd)
    warnings: list[str] = []
    entries: list[StoreEntry] = []

    if not store_root.exists():
        return {"entries": [], "total": 0, "warnings": ["Memory store not found."]}

    for path in sorted(store_root.rglob("*.md")):
        if (
            not path.is_file()
            or path.name == "index.md"
            or _is_ignored_local_memory_path(store_root.parent, path)
        ):
            continue

        sp = _path_to_store_path(store_root, path)

        # Filter by prefix
        if prefix and not sp.startswith(prefix.strip("/")):
            continue

        try:
            metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            warnings.append(f"Could not parse store file: {path}")
            continue

        file_tags = metadata.get("tags", [])
        if not isinstance(file_tags, list):
            file_tags = []

        # Filter by tags (intersection)
        if tags and not set(tags).intersection(set(file_tags)):
            continue

        entries.append(
            {
                "store_path": sp,
                "path": str(path.resolve()),
                "summary": str(metadata.get("summary", "")),
                "priority": str(metadata.get("priority", "medium")),
                "tags": file_tags,
                "last_updated": str(metadata.get("last_updated", "")),
            }
        )

    # Sort by priority (high first), then alphabetically
    entries.sort(key=lambda e: (PRIORITY_ORDER.get(e["priority"], 1), e["store_path"]))

    total = len(entries)
    if total > max_results:
        entries = entries[:max_results]
        warnings.append(f"Results truncated to {max_results} of {total} total entries.")

    return {"entries": entries, "total": total, "warnings": warnings}


def delete_memory_store(
    cwd: str,
    store_path: str,
) -> WriteResult:
    """Remove a store file and clean up empty parent directories."""
    path = _resolve_store_file(cwd, store_path)
    if not path.exists():
        raise FileNotFoundError(f"Memory store file not found: {store_path}")

    with locked_file(path):
        path.unlink()

    # Clean up empty parent directories within memory-store/
    store_root = memory_store_dir(cwd)
    current = path.parent
    while current != store_root and current.is_relative_to(store_root):
        try:
            remaining = [f for f in current.iterdir() if f.name != ".gitkeep"]
            if not remaining:
                # Remove .gitkeep if it exists, then the dir
                gitkeep = current / ".gitkeep"
                if gitkeep.exists():
                    gitkeep.unlink()
                current.rmdir()
                current = current.parent
            else:
                break
        except OSError:
            break

    return {
        "changed": True,
        "path": str(path.resolve()),
        "redactions": 0,
        "warnings": [],
    }
