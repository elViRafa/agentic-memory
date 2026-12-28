"""Reconcile the lifecycle of candidate notes during Dream."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from memory_fabric.frontmatter import FrontmatterError, dump_frontmatter, parse_frontmatter
from memory_fabric.storage._shared import (
    _get_section_key,
    _has_broken_evidence,
    _is_generated_file,
    _is_ignored_local_memory_path,
    _iter_markdown_files,
)
from memory_fabric.storage.close import (
    clear_age_only_stale_on_standing,
    is_standing_role,
    live_posture_body,
    role_for_section_key,
)
from memory_fabric.storage.hygiene import (
    demote_sibling_next_session_files,
    is_posture_path,
)


def _update_candidate_lifecycle(candidate_root: Path, warnings: list[str]) -> None:
    # Age is not truth for standing roles. Clear age-only stale on steering /
    # decisions / schemas / architecture when there is no successor. Other
    # roles may still receive a soft age stamp for doctor visibility, but
    # dream paraphrases no longer clear it via last_updated refresh.
    cleared = clear_age_only_stale_on_standing(candidate_root)
    for key in cleared[:10]:
        warnings.append(
            f"Cleared age-only stale on standing section `{key}` "
            "(no superseded_by; age is not truth)."
        )
    if len(cleared) > 10:
        warnings.append(f"…and {len(cleared) - 10} more age-only stale clears.")

    now_dt = datetime.now(UTC)
    for path in _iter_markdown_files(candidate_root):
        if path.name == "index.md" or _is_ignored_local_memory_path(candidate_root, path):
            continue
        if _is_generated_file(path):
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
            key = _get_section_key(candidate_root, path)
            role = role_for_section_key(key, role=str(metadata.get("role") or "") or None)
            if is_standing_role(role):
                # Standing decisions / steering are never age-stamped.
                continue
            lu_str = metadata.get("last_updated")
            status = str(metadata.get("review_status") or "").strip().lower()
            if not lu_str or _has_broken_evidence(metadata):
                continue
            if str(metadata.get("superseded_by") or "").strip():
                continue
            lu_dt = datetime.fromisoformat(lu_str.replace("Z", "+00:00"))
            if lu_dt.tzinfo is None:
                lu_dt = lu_dt.replace(tzinfo=UTC)
            age_days = (now_dt - lu_dt).days
            # Reviews and evidence verification share this field. Only stamp a blank status.
            if age_days > 30 and not status:
                metadata["review_status"] = "stale"
                path.write_text(dump_frontmatter(metadata, body), encoding="utf-8")
                warnings.append(
                    f"Section `{key}` has not been updated in over 30 days and is marked as stale."
                )
            elif age_days <= 30 and status == "stale":
                metadata.pop("review_status", None)
                path.write_text(dump_frontmatter(metadata, body), encoding="utf-8")
                warnings.append(f"Cleared sticky stale on `{key}` (last_updated within 30 days).")
        except (OSError, UnicodeDecodeError, FrontmatterError, ValueError) as exc:
            warnings.append(f"Skipped staleness check for {path.name}: {exc}")

    # Demote historical next-session siblings when a current-posture file exists,
    # except paths the live posture slice still names.
    candidate_store = candidate_root / "memory-store"
    if candidate_store.is_dir():
        for path in _iter_markdown_files(candidate_store):
            if path.name == "index.md":
                continue
            try:
                metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, FrontmatterError):
                continue
            store_path = str(metadata.get("store_path") or "")
            if not store_path:
                rel = path.relative_to(candidate_store).as_posix()
                store_path = rel[:-3] if rel.endswith(".md") else rel
            if not is_posture_path(store_path, role=str(metadata.get("role") or "") or None):
                continue
            if str(metadata.get("superseded_by") or "").strip():
                continue
            _packed, keep_paths = live_posture_body(body)
            demoted = demote_sibling_next_session_files(
                candidate_store, store_path, keep_paths=keep_paths
            )
            if demoted:
                sample = ", ".join(demoted[:5])
                warnings.append(
                    f"Dream demoted next-session siblings of `{store_path}` "
                    f"to low + superseded_by: {sample}."
                )
