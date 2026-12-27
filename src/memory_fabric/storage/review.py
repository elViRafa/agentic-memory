"""Pending reviews, including legacy store-backed review IDs."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, TypedDict

from memory_fabric.contracts import ReviewActionResult, ReviewEntry, ReviewListResult
from memory_fabric.frontmatter import FrontmatterError, dump_frontmatter, parse_frontmatter
from memory_fabric.locking import locked_file
from memory_fabric.paths import local_memory_dir, memory_store_dir
from memory_fabric.security import redact_secrets
from memory_fabric.storage._shared import (
    _has_broken_evidence,
    _is_ignored_local_memory_path,
    _iter_markdown_files,
    _path_to_store_path,
    _resolve_store_file,
    _validate_store_path,
)
from memory_fabric.storage.close import (
    body_claims_superseded_without_field,
    close_store_file,
    extract_named_store_paths,
    is_closed_metadata,
)
from memory_fabric.storage.store import write_memory_store
from memory_fabric.templates import now_iso

_PENDING_STATUSES = frozenset({"pending", "needs-review"})
_PENDING_TAGS = frozenset({"needs-review", "passive-capture", "contradiction-review"})
_SETTLED_STATUSES = frozenset({"promoted", "dropped", "discarded", "consolidated"})
_REVISION_KINDS = frozenset({"reversal", "numeric", "polarity", "llm"})


class _Review(TypedDict):
    metadata: dict[str, Any]
    body: str


def _is_pending(metadata: dict[str, Any]) -> bool:
    status = str(metadata.get("review_status") or "").strip().lower()
    tags = metadata.get("tags")
    return status in _PENDING_STATUSES or (
        status not in _SETTLED_STATUSES
        and isinstance(tags, list)
        and bool(_PENDING_TAGS.intersection(str(tag).lower() for tag in tags))
    )


def _queue_path(cwd: str) -> Path:
    return local_memory_dir(cwd) / "evals" / "reviews.json"


def _load_queue(path: Path) -> dict[str, _Review]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(document, dict) or document.get("version") != 1:
        raise ValueError(f"Unsupported review queue format: {path}")
    records = document.get("records")
    if not isinstance(records, dict) or any(
        not isinstance(record, dict)
        or not isinstance(record.get("metadata"), dict)
        or not isinstance(record.get("body"), str)
        for record in records.values()
    ):
        raise ValueError(f"Invalid review records: {path}")
    return records


def _save_queue(path: Path, records: dict[str, _Review]) -> None:
    # Flush a sibling first. A crash or failed replace leaves the previous
    # queue and every legacy source available for retry.
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump({"version": 1, "records": records}, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _normalize_source(value: Any) -> str:
    text = str(value or "").strip().casefold().replace("\\", "/")
    return text.removeprefix("store:").lstrip("/").removeprefix("memory-store/").removesuffix(".md")


def _review_key(review_id: str, metadata: dict[str, Any]) -> tuple[str, str, str]:
    kind = str(metadata.get("contradiction_kind") or "").strip().lower()
    candidate = _normalize_source(metadata.get("close_candidate"))
    successor = _normalize_source(metadata.get("close_successor"))
    if not kind or not candidate:
        return ("id", review_id, "")
    a, b = sorted((candidate, successor))
    return kind, a, b


def _legacy_records(cwd: str, warnings: list[str]) -> Iterator[tuple[str, Path, _Review]]:
    root = memory_store_dir(cwd)
    for path in _iter_markdown_files(root / "reviews"):
        if path.name == "index.md" or path.is_symlink():
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError) as exc:
            warnings.append(f"{path}: {exc}")
            continue
        if not (
            _is_pending(metadata)
            or metadata.get("contradiction_kind")
            or path.stem.startswith(("contradiction-", "prose-superseded-"))
        ):
            continue
        yield _path_to_store_path(root, path), path, {"metadata": metadata, "body": body}


def _retire_review_map(cwd: str) -> bool:
    path = local_memory_dir(cwd) / "reviews.md"
    try:
        metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, FrontmatterError):
        return False
    digest = hashlib.md5(body.strip().encode("utf-8")).hexdigest()
    if metadata.get("generated") and metadata.get("body_hash") == digest:
        path.unlink()
        return True
    return False


def migrate_legacy_reviews(cwd: str) -> tuple[list[str], list[str]]:
    path = _queue_path(cwd)
    warnings: list[str] = []
    removed: list[str] = []
    with locked_file(path):
        records = _load_queue(path)
        legacy = list(_legacy_records(cwd, warnings))
        new = {key: item for key, _, item in legacy if key not in records}
        if new:
            records.update(new)
            _save_queue(path, records)
        for key, source, item in legacy:
            stored = records[key]
            # The queue may already have settled this ID. Preserve a differently
            # edited legacy record for manual review rather than overwriting it.
            if stored["body"] != item["body"]:
                warnings.append(
                    f"{source}: review ID has different queued content; kept legacy copy."
                )
                continue
            source.unlink(missing_ok=True)
            removed.append(source.relative_to(local_memory_dir(cwd)).as_posix())
        if _retire_review_map(cwd):
            removed.append("reviews.md")
    return removed, warnings


def _record_groups(records: dict[str, _Review]) -> dict[tuple[str, str, str], list[str]]:
    groups: dict[tuple[str, str, str], list[str]] = {}
    for review_id, record in sorted(records.items()):
        groups.setdefault(_review_key(review_id, record["metadata"]), []).append(review_id)
    return groups


def _entry(review_id: str, path: Path, record: _Review) -> ReviewEntry:
    metadata = record["metadata"]
    return {
        "store_path": review_id,
        "path": str(path),
        "title": str(metadata.get("title") or review_id.rsplit("/", 1)[-1]),
        "summary": str(metadata.get("summary") or ""),
        "review_status": str(metadata.get("review_status") or "pending"),
        "preview": record["body"].strip()[:400],
    }


def _pending_proposals(cwd: str, warnings: list[str]) -> list[ReviewEntry]:
    queue_path = _queue_path(cwd)
    try:
        records = _load_queue(queue_path)
    except (OSError, ValueError) as exc:
        warnings.append(str(exc))
        records = {}
    paths = dict.fromkeys(records, queue_path)
    for key, legacy_path, record in _legacy_records(cwd, warnings):
        if key not in records:
            records[key] = record
            paths[key] = legacy_path
    return [
        _entry(keys[0], paths[keys[0]], records[keys[0]])
        for keys in _record_groups(records).values()
        if all(_is_pending(records[key]["metadata"]) for key in keys)
    ]


def count_pending_proposals(cwd: str) -> int:
    return len(_pending_proposals(cwd, []))


def list_pending_reviews(cwd: str, max_results: int = 100) -> ReviewListResult:
    """List unique pending review proposals and existing passive captures."""
    store = memory_store_dir(cwd)
    memory = local_memory_dir(cwd)
    warnings: list[str] = []
    entries = _pending_proposals(cwd, warnings)
    for path in _iter_markdown_files(store):
        if path.name == "index.md" or _is_ignored_local_memory_path(memory, path):
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
            warnings.append(f"{path}: {exc}")
            continue
        if _is_pending(metadata):
            entries.append(
                _entry(
                    _path_to_store_path(store, path),
                    path,
                    {
                        "metadata": metadata,
                        "body": body,
                    },
                )
            )
    if not store.is_dir() and not _queue_path(cwd).is_file():
        warnings.append("Memory store not found.")
    entries.sort(key=lambda entry: entry["store_path"])
    return {"entries": entries[: max(0, max_results)], "total": len(entries), "warnings": warnings}


def _queue_records(cwd: str, proposals: Iterable[tuple[str, _Review]], max_new: int) -> list[str]:
    path = _queue_path(cwd)
    with locked_file(path):
        records = _load_queue(path)
        existing = set(_record_groups(records))
        for review_id, _, record in _legacy_records(cwd, []):
            existing.add(_review_key(review_id, record["metadata"]))
        added: list[str] = []
        for review_id, record in proposals:
            if len(added) >= max_new:
                break
            key = _review_key(review_id, record["metadata"])
            if key in existing or review_id in records:
                continue
            records[review_id] = record
            existing.add(key)
            added.append(review_id)
        if added:
            _save_queue(path, records)
        return added


def _proposal(kind: str, candidate: str, successor: str, body: str) -> tuple[str, _Review]:
    prose = kind == "prose-superseded"
    prefix = kind if prose else "contradiction"
    digest = hashlib.md5(
        f"{'prose' if prose else kind}:{candidate}:{successor}".encode()
    ).hexdigest()[:10]
    slug = re.sub(r"[^a-z0-9]+", "-", candidate).strip("-")[:40]
    review_id = f"reviews/{prefix}-{slug}-{digest}"
    title = f"{'Prose superseded' if prose else 'Contradiction'} review: {candidate}"
    return review_id, {
        "metadata": {
            "store_path": review_id,
            "title": title,
            "summary": title,
            "priority": "low",
            "tags": ["contradiction-review", "needs-review"],
            "review_status": "pending",
            "close_candidate": candidate,
            "close_successor": successor,
            "suggested_close_kind": "revision" if kind in _REVISION_KINDS else "update",
            "contradiction_kind": kind,
            "last_queued": now_iso(),
        },
        "body": redact_secrets(body)[0],
    }


def _eligible_source(path: str) -> bool:
    if not path or path.startswith("reviews/"):
        return False
    try:
        _validate_store_path(path)
    except ValueError:
        return False
    return True


def _contradiction_proposals(hits: list[Any]) -> Iterator[tuple[str, _Review]]:
    for hit in hits:
        kind = str(getattr(hit, "kind", "") or "llm")
        a = _normalize_source(getattr(hit, "store_path_a", ""))
        b = _normalize_source(getattr(hit, "store_path_b", ""))
        evidence = str(getattr(hit, "evidence", "") or "")
        successor = _normalize_source(evidence) if kind == "replacement" and "/" in evidence else b
        candidate = a if successor != a else b
        if candidate == successor or not (
            _eligible_source(candidate) and _eligible_source(successor)
        ):
            continue
        description = str(getattr(hit, "message", "") or "")
        body = f"Proposed close: {candidate} → {successor} ({kind}).\n\n{description}\n"
        if evidence and evidence != successor:
            body += f"\nEvidence: {evidence}\n"
        yield _proposal(kind, candidate, successor, body)


def queue_contradiction_reviews(cwd: str, hits: list[Any], *, max_new: int = 20) -> list[str]:
    return _queue_records(cwd, _contradiction_proposals(hits), max_new) if hits else []


def _prose_proposals(cwd: str) -> Iterator[tuple[str, _Review]]:
    root = memory_store_dir(cwd)
    for path in _iter_markdown_files(root):
        if path.name == "index.md" or _is_ignored_local_memory_path(root.parent, path):
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        if not body_claims_superseded_without_field(metadata, body):
            continue
        candidate = _path_to_store_path(root, path)
        successor = next(
            (
                item
                for raw in extract_named_store_paths(body[:1200])
                if (item := _normalize_source(raw)) != candidate and _eligible_source(item)
            ),
            "",
        )
        preview = (
            "Prose claims supersession without a structured close.\n\n"
            f"Candidate to close: {candidate}\n"
            f"Suggested successor: {successor or '(none named)'}\n"
        )
        yield _proposal("prose-superseded", candidate, successor, preview)


def queue_prose_superseded_reviews(cwd: str, *, max_new: int = 20) -> list[str]:
    return _queue_records(cwd, _prose_proposals(cwd), max_new)


def _check_destination(destination: Path) -> None:
    existing, _ = parse_frontmatter(destination.read_text(encoding="utf-8"))
    if _has_broken_evidence(existing):
        raise ValueError("Repair and verify the broken destination before promotion.")
    if is_closed_metadata(existing) or str(
        existing.get("review_status") or ""
    ).strip().lower() not in {"", "current", "stale-line"}:
        raise ValueError("Choose a destination without closed or conflicting review state.")


def _promote(
    cwd: str, store_path: str, target_store_path: str, source: Path, record: _Review
) -> ReviewActionResult:
    metadata = record["metadata"]
    if _has_broken_evidence(metadata):
        raise ValueError("Repair and verify broken evidence before promoting a review.")
    if (
        is_closed_metadata(metadata)
        or str(metadata.get("review_status") or "").strip().lower() in _SETTLED_STATUSES
    ):
        raise ValueError("Cannot promote a closed or settled review.")
    candidate = str(metadata.get("close_candidate") or "").strip()
    successor = str(metadata.get("close_successor") or "").strip()
    # A prose proposal with no named successor uses the promoter's target.
    if candidate and not successor and target_store_path:
        successor = target_store_path
    warnings: list[str] = []
    action = "promote"
    result_path = str(source)
    if candidate and successor:
        if candidate == successor or not (
            _eligible_source(candidate) and _eligible_source(successor)
        ):
            raise ValueError("A close needs two distinct memory store paths.")
        _check_destination(_resolve_store_file(cwd, successor))
        closed = close_store_file(
            memory_store_dir(cwd),
            candidate,
            successor=successor,
            close_kind=str(metadata.get("suggested_close_kind") or "update"),
        )
        warnings.append(
            f"Closed {candidate} with superseded_by: {successor}."
            if closed
            else f"Promote recorded but {candidate} was missing or already closed."
        )
        action = "promote-close"
        target_store_path = successor
    else:
        if not target_store_path or not _eligible_source(target_store_path):
            raise ValueError(
                "A target memory store path is required for non-contradiction reviews."
            )
        destination = _resolve_store_file(cwd, target_store_path)
        if destination.is_file():
            _check_destination(destination)
        citations = metadata.get("evidence", [])
        if not isinstance(citations, list) or any(
            not isinstance(ref, str) or not ref.strip() for ref in citations
        ):
            raise ValueError("Repair malformed evidence before promotion.")
        tags = metadata.get("tags")
        safe_tags = (
            [str(tag) for tag in tags if str(tag).lower() not in _PENDING_TAGS]
            if isinstance(tags, list)
            else []
        )
        provenance = (
            f"_Promoted from {store_path} (review queue). "
            f"Original status: {metadata.get('review_status') or 'pending'}_\n\n"
        )
        write_result = write_memory_store(
            cwd,
            store_path=target_store_path,
            content=provenance + record["body"],
            title=str(metadata.get("title") or target_store_path.rsplit("/", 1)[-1]),
            tags=[*safe_tags, "promoted"],
            evidence=citations or None,
            priority=str(metadata.get("priority") or "medium"),
        )
        with locked_file(destination):
            dest_meta, dest_body = parse_frontmatter(destination.read_text(encoding="utf-8"))
            if _has_broken_evidence(dest_meta):
                raise ValueError("Destination now has broken evidence.")
            dest_meta.update(promoted_from=store_path, review_status="current")
            destination.write_text(dump_frontmatter(dest_meta, dest_body), encoding="utf-8")
        result_path = write_result["path"]
        warnings.extend(write_result["warnings"])
    metadata.update(review_status="promoted", promoted_to=target_store_path)
    return {
        "changed": True,
        "action": action,
        "store_path": store_path,
        "target_store_path": target_store_path,
        "path": result_path,
        "warnings": warnings,
    }


def _drop(store_path: str, path: Path, record: _Review) -> ReviewActionResult:
    metadata = record["metadata"]
    tags = metadata.get("tags")
    tag_list = [str(tag) for tag in tags] if isinstance(tags, list) else []
    if _has_broken_evidence(metadata):
        metadata["evidence_status"] = "broken-evidence"
    metadata.update(
        review_status="dropped",
        tags=[tag for tag in tag_list if tag.lower() not in {"needs-review", "dropped"}]
        + ["dropped"],
    )
    return {
        "changed": True,
        "action": "drop",
        "store_path": store_path,
        "target_store_path": "",
        "path": str(path),
        "warnings": [],
    }


def _review_action(cwd: str, store_path: str, target: str | None) -> ReviewActionResult:
    review_id = "/".join(_validate_store_path(store_path))
    if review_id.startswith("reviews/"):
        path = _queue_path(cwd)
        with locked_file(path):
            records = _load_queue(path)
            for key, _, legacy in _legacy_records(cwd, []):
                records.setdefault(key, legacy)
            if review_id not in records:
                raise FileNotFoundError(f"Review source not found: {store_path}")
            record = records[review_id]
            aliases = _record_groups(records)[_review_key(review_id, record["metadata"])]
            active = all(_is_pending(records[key]["metadata"]) for key in aliases)
            if not active:
                return {
                    "changed": False,
                    "action": "drop" if target is None else "promote",
                    "store_path": store_path,
                    "target_store_path": "",
                    "path": str(path),
                    "warnings": ["This review has already been settled."],
                }
            result = (
                _drop(store_path, path, record)
                if target is None
                else _promote(cwd, store_path, target, path, record)
            )
            for alias in aliases:
                meta = records[alias]["metadata"]
                meta["review_status"] = record["metadata"]["review_status"]
                if result["target_store_path"]:
                    meta["promoted_to"] = result["target_store_path"]
            _save_queue(path, records)
            return result

    path = _resolve_store_file(cwd, review_id)
    metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    record = {"metadata": metadata, "body": body}
    result = (
        _drop(store_path, path, record)
        if target is None
        else _promote(cwd, store_path, target, path, record)
    )
    if target != review_id:
        path.write_text(dump_frontmatter(metadata, body), encoding="utf-8")
    return result


def promote_review(cwd: str, store_path: str, target_store_path: str) -> ReviewActionResult:
    return _review_action(cwd, store_path, target_store_path)


def drop_review(cwd: str, store_path: str) -> ReviewActionResult:
    return _review_action(cwd, store_path, None)


def count_pending_reviews(cwd: str) -> int:
    return list_pending_reviews(cwd, max_results=0)["total"]
