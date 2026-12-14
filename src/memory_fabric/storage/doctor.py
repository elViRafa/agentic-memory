"""Inspect project status and run Memory Fabric health checks."""

from __future__ import annotations

import os
import shutil
from datetime import UTC
from pathlib import Path
from typing import Any

from memory_fabric.contracts import DoctorResult, StatusResult
from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import global_memory_dir, local_memory_dir, project_root
from memory_fabric.storage._doctor_environment import (
    _check_cursor_session_hooks,
    _check_hook_health,
    _check_install_drift,
    _check_llm_provider,
    _check_pypi_drift,
)
from memory_fabric.storage._doctor_memory import (
    _check_adr_in_diary_prefix,
    _check_contradictions,
    _check_directive_budget,
    _check_ignored_agent_files,
    _check_legacy_flat_sections,
    _check_mangled_slugs,
    _check_off_topic_failures,
    _check_placeholder_steering,
    _check_priority_inflation,
    _check_prose_superseded,
    _check_resolved_high_priority,
    _check_stale_candidates,
    _check_stale_fabric_blocks,
    _check_stale_only_decisions,
    _check_steering_secrets,
    _check_weak_store_summaries,
)
from memory_fabric.storage._shared import (
    _index_group_key,
    _is_ignored_local_memory_path,
    _is_store_path,
    _iter_markdown_files,
    _path_to_store_path,
    estimate_tokens,
)
from memory_fabric.storage.sync_agents import delivery_health
from memory_fabric.version import __version__


def status(cwd: str) -> StatusResult:
    memory_dir = local_memory_dir(cwd)
    local_files = (
        [str(path) for path in _iter_markdown_files(memory_dir)] if memory_dir.exists() else []
    )

    sizes: dict[str, dict[str, int]] = {}
    if memory_dir.exists():
        for path in _iter_markdown_files(memory_dir):
            if _is_ignored_local_memory_path(memory_dir, path):
                continue
            try:
                content = path.read_text(encoding="utf-8")
                sizes[path.name] = {
                    "bytes": len(content.encode("utf-8")),
                    "tokens": estimate_tokens(content),
                }
            except (OSError, UnicodeDecodeError):
                pass  # size/token stats are informational; a skipped file just omits a row

    from memory_fabric.storage.capture import capture_stats
    from memory_fabric.storage.snapshots import list_snapshots

    snapshots = list_snapshots(cwd) if memory_dir.exists() else []
    candidates_root = memory_dir / "candidates"
    candidates_count = (
        sum(1 for p in candidates_root.iterdir() if p.is_dir()) if candidates_root.is_dir() else 0
    )

    return {
        "cwd": str(project_root(cwd)),
        "memory_dir": str(memory_dir),
        "memory_exists": memory_dir.exists(),
        "global_dir": str(global_memory_dir()),
        "provider_configured": bool(os.environ.get("MEMORY_FABRIC_LLM_PROVIDER")),
        "local_files": local_files,
        "memory_sizes": sizes,
        "version": __version__,
        "capture": capture_stats(cwd),
        "snapshots": {
            "count": len(snapshots),
            "latest": snapshots[0]["name"] if snapshots else None,
        },
        "candidates_count": candidates_count,
        "diary": _diary_status_block(cwd),
    }


def _diary_status_block(cwd: str) -> dict[str, Any]:
    try:
        from memory_fabric.diary import status as diary_status

        result = diary_status(cwd)
        return {
            "approved": result["approved"],
            "level": result["level"],
            "events_today": result["events_today"],
            "last_pack": result["last_pack"],
            "muted": result["muted"],
        }
    except Exception:  # noqa: BLE001 - status must never fail because the diary is unavailable.
        return {"approved": False}


def _merge_driver_warnings(cwd: str) -> list[str]:
    """Warn when the semantic merge driver will not actually run.

    Three independent failures, all silent — git just falls back to a textual
    merge and writes conflict markers into memory files:

    1. `.gitattributes` declares the driver (committed, shared) but this clone
       never registered the command (per-clone, by git's design). The single
       most common way memory conflicts show up on a team: whoever ran
       `init --merge-driver` committed the attribute, and every teammate's
       fresh clone starts without the local half.
    2. The command is registered but `.gitattributes` doesn't point at it, so
       git never calls it.
    3. The command is registered but no longer resolves — a venv that moved or
       was rebuilt, or a `.git/config` copied from another machine.
    """
    # Imported lazily: merge_driver imports from this package.
    from memory_fabric.merge_driver import merge_driver_status

    try:
        status = merge_driver_status(cwd)
    except Exception as exc:  # noqa: BLE001 - a diagnostic must never fail doctor.
        return [f"Could not determine merge-driver status: {exc}"]

    if status["declared"] and not status["registered"]:
        return [
            "This repo declares the Memory Fabric merge driver in .gitattributes, but this "
            "clone has not registered it, so .ai-memory files will produce textual merge "
            "conflicts. Run `ai-memory init --merge-driver` (per-clone, by git's design). "
            "Already mid-merge? `ai-memory resolve-conflicts`."
        ]
    if status["registered"] and not status["declared"]:
        return [
            "The Memory Fabric merge driver is registered in this clone but no .gitattributes "
            "rule points at it, so git never calls it. Run `ai-memory init --merge-driver` and "
            "commit .gitattributes."
        ]
    if status["registered"] and not status["command_ok"]:
        return [
            "The Memory Fabric merge driver is registered in this clone but its command does "
            f"not resolve to anything executable here: `{status['command']}`. Git will fall "
            "back to a plain textual merge and write conflict markers into .ai-memory files. "
            "Re-run `ai-memory init --merge-driver` from the environment where memory-fabric "
            "is installed."
        ]
    return []


def _listed_index_labels(body: str) -> set[str]:
    listed: set[str] = set()
    for line in body.splitlines():
        if line.strip().startswith("|") and not line.strip().startswith("| ---"):
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if parts:
                sec_raw = parts[0]
                if sec_raw.startswith("`") and sec_raw.endswith("`"):
                    listed.add(sec_raw.strip("`"))
    return listed


def _missing_index_warning(count_label: str, missing: set[str]) -> str | None:
    """One warning with a count and up to five sample paths."""
    if not missing:
        return None
    ordered = sorted(missing)
    sample = ", ".join(f"`{item}`" for item in ordered[:5])
    extra = f" (+{len(ordered) - 5} more)" if len(ordered) > 5 else ""
    return f"{len(ordered)} {count_label}: {sample}{extra}"


def missing_store_index_paths(memory_dir: Path) -> list[str]:
    """Store paths present on disk and absent from ``memory-store/index.md``."""
    store_root = memory_dir / "memory-store"
    if not store_root.is_dir():
        return []
    index_path = store_root / "index.md"
    if not index_path.is_file():
        missing: set[str] = set()
        for path in _iter_markdown_files(store_root):
            if path.name == "index.md" or _is_ignored_local_memory_path(memory_dir, path):
                continue
            try:
                sp = _path_to_store_path(store_root, path)
            except ValueError:
                continue
            missing.add(_index_group_key(sp) or sp)
        return sorted(missing)
    try:
        _meta, body = parse_frontmatter(index_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, FrontmatterError):
        return []
    listed = _listed_index_labels(body)
    existing: set[str] = set()
    for path in _iter_markdown_files(store_root):
        if path.name == "index.md" or _is_ignored_local_memory_path(memory_dir, path):
            continue
        try:
            sp = _path_to_store_path(store_root, path)
        except ValueError:
            continue
        existing.add(_index_group_key(sp) or sp)
    return sorted(existing - listed)


def store_index_is_stale(cwd: str) -> bool:
    """True when ``memory-store/index.md`` is missing store paths."""
    return bool(missing_store_index_paths(local_memory_dir(cwd)))


def doctor(cwd: str, check_network: bool = False) -> DoctorResult:
    memory_dir = local_memory_dir(cwd)
    errors: list[str] = []
    warnings: list[str] = []
    checked_files: list[str] = []

    if not memory_dir.exists():
        errors.append(f"Local memory directory does not exist: {memory_dir}")
        return {"ok": False, "errors": errors, "warnings": warnings, "checked_files": checked_files}

    # Check directory permissions
    if not os.access(memory_dir, os.R_OK):
        errors.append(f"Memory directory is not readable: {memory_dir}")
    if not os.access(memory_dir, os.W_OK):
        errors.append(f"Memory directory is not writable: {memory_dir}")

    try:
        from memory_fabric._mcp_sdk import SDK_MAJOR
    except ImportError as exc:
        warnings.append(f"MCP SDK could not be loaded: {exc}")
    else:
        if not SDK_MAJOR:
            warnings.append(
                "Optional package `mcp` is not installed; MCP server tools will be unavailable."
            )

    warnings.extend(_merge_driver_warnings(cwd))

    for path in _iter_markdown_files(memory_dir):
        if _is_ignored_local_memory_path(memory_dir, path):
            continue
        checked_files.append(str(path))
        # Check permissions
        if not os.access(path, os.R_OK):
            errors.append(f"File is not readable: {path}")
        if not os.access(path, os.W_OK):
            errors.append(f"File is not writable: {path}")

        try:
            metadata, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
            errors.append(f"{path}: {exc}")
            continue

        is_store = _is_store_path(memory_dir, path)
        name_field = "store_path" if is_store else "section"
        for field in [name_field, "summary", "priority", "tags", "schema_version", "last_updated"]:
            if field not in metadata:
                errors.append(f"{path}: missing required field `{field}`")
        if metadata.get("priority") not in {"high", "medium", "low"}:
            errors.append(f"{path}: priority must be high, medium, or low")
        if not isinstance(metadata.get("tags"), list):
            errors.append(f"{path}: tags must be an inline list")
        # v1.1 routing keys: optional, but strictly boolean when present.
        for routing_key in ("sync", "context"):
            if routing_key in metadata and not isinstance(metadata[routing_key], bool):
                errors.append(
                    f"{path}: `{routing_key}` must be a boolean (true/false), "
                    f"got: {metadata[routing_key]!r}"
                )

    index_path = memory_dir / "index.md"
    if not index_path.exists():
        warnings.append("index.md is missing")
    else:
        try:
            _index_metadata, index_body = parse_frontmatter(index_path.read_text(encoding="utf-8"))
            listed_sections = _listed_index_labels(index_body)

            existing_local_sections = {
                path.stem
                for path in _iter_markdown_files(memory_dir)
                if path.name != "index.md"
                and not _is_ignored_local_memory_path(memory_dir, path)
                and not _is_store_path(memory_dir, path)
            }

            missing_in_index = existing_local_sections - listed_sections
            extra_in_index = {
                sec for sec in listed_sections - existing_local_sections if "/" not in sec
            }

            missing_local = _missing_index_warning(
                "sections exist in local memory but are missing from index.md",
                missing_in_index,
            )
            if missing_local:
                warnings.append(
                    missing_local
                    + " (run `ai-memory dream --mode light --apply` to regenerate the index)"
                )
            for sec in extra_in_index:
                warnings.append(
                    f"Section `{sec}` is listed in index.md but the corresponding file does not exist"
                )
        except Exception as exc:  # noqa: BLE001 - reported via errors, not swallowed.
            errors.append(f"Failed to check index consistency: {exc}")

    # Verify consistency of memory-store sub-index
    store_root = memory_dir / "memory-store"
    if store_root.exists():
        store_index_path = store_root / "index.md"
        if not store_index_path.exists():
            warnings.append(
                "memory-store/index.md is missing "
                "(run `ai-memory dream --mode light --apply` to generate it)"
            )
        else:
            try:
                _store_meta, store_body = parse_frontmatter(
                    store_index_path.read_text(encoding="utf-8")
                )
                listed_store_paths = _listed_index_labels(store_body)

                # Grouped paths (passive commit captures) are listed once per
                # group, so compare against the same labels the index writes —
                # otherwise every captured commit would look "missing".
                existing_store_paths = set()
                for path in _iter_markdown_files(store_root):
                    if path.name == "index.md" or _is_ignored_local_memory_path(memory_dir, path):
                        continue
                    sp = _path_to_store_path(store_root, path)
                    existing_store_paths.add(_index_group_key(sp) or sp)

                missing_in_store_index = existing_store_paths - listed_store_paths
                extra_in_store_index = listed_store_paths - existing_store_paths

                missing_store = _missing_index_warning(
                    "store files exist but are missing from memory-store/index.md",
                    missing_in_store_index,
                )
                if missing_store:
                    warnings.append(missing_store)
                for sp in sorted(extra_in_store_index):
                    if sp.startswith("reviews/"):
                        continue
                    warnings.append(
                        f"Store file `{sp}` is listed in memory-store/index.md but the file does not exist"
                    )
            except Exception as exc:  # noqa: BLE001 - reported via errors, not swallowed.
                errors.append(f"Failed to check memory-store index consistency: {exc}")

    _check_legacy_flat_sections(memory_dir, warnings)
    _check_directive_budget(memory_dir, warnings)
    _check_steering_secrets(memory_dir, warnings)
    _check_stale_fabric_blocks(cwd, warnings)
    agents = delivery_health(cwd, errors, warnings)
    candidates = list(agents["targets"])
    if agents["layout"] == "hybrid":
        candidates.append(".ai-memory/config.toml")
    _check_ignored_agent_files(cwd, warnings, candidates)
    _check_hook_health(cwd, warnings)
    _check_cursor_session_hooks(cwd, warnings)
    _check_install_drift(cwd, warnings)
    _check_llm_provider(warnings, check_network=check_network)
    _check_freshness_signals(cwd, memory_dir, warnings)
    _check_resolved_high_priority(memory_dir, warnings)
    _check_priority_inflation(memory_dir, warnings)
    _check_placeholder_steering(memory_dir, warnings)
    _check_weak_store_summaries(memory_dir, warnings)
    _check_stale_candidates(memory_dir, warnings)
    _check_mangled_slugs(memory_dir, warnings)
    _check_contradictions(memory_dir, warnings)
    _check_stale_only_decisions(memory_dir, warnings)
    _check_prose_superseded(memory_dir, warnings)
    _check_off_topic_failures(memory_dir, warnings)
    _check_adr_in_diary_prefix(memory_dir, warnings)
    if check_network:
        _check_pypi_drift(warnings)

    if not shutil.which("rg"):
        warnings.append("rg not found; keyword search will use Python fallback")

    return {
        "ok": not errors,
        "agents": agents,
        "errors": errors,
        "warnings": warnings,
        "checked_files": checked_files,
    }


def _check_freshness_signals(cwd: str, memory_dir: Path, warnings: list[str]) -> None:
    """Warn when the store looks unconsolidated: stale deep dream, pending pile."""
    try:
        stale_days = int(os.environ.get("MEMORY_FABRIC_STALE_DREAM_DAYS", "14"))
    except (ValueError, TypeError):
        stale_days = 14
    try:
        pending_threshold = int(os.environ.get("MEMORY_FABRIC_PENDING_REVIEW_WARN", "20"))
    except (ValueError, TypeError):
        pending_threshold = 20

    try:
        from memory_fabric.storage.review import count_pending_reviews

        pending = count_pending_reviews(cwd)
    except Exception:  # noqa: BLE001 - doctor must not fail on a review scan.
        pending = 0

    stamp = memory_dir / "private" / "last_deep_dream"
    age_days: float | None = None
    if stamp.exists():
        try:
            from datetime import datetime

            raw = stamp.read_text(encoding="utf-8").strip()
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            age_days = (datetime.now(UTC) - dt.astimezone(UTC)).total_seconds() / 86400
        except (OSError, UnicodeDecodeError, ValueError):
            age_days = None
    if pending > 0 and age_days is None:
        warnings.append(
            "No deep-dream stamp found (`.ai-memory/private/last_deep_dream`) "
            f"and {pending} capture(s) are still pending review. "
            "Run `ai-memory dream --mode deep --apply` or `ai-memory review`."
        )
    elif stale_days > 0 and age_days is not None and age_days > stale_days:
        warnings.append(
            f"Last deep dream was {age_days:.0f} days ago "
            f"(threshold {stale_days}; MEMORY_FABRIC_STALE_DREAM_DAYS). "
            "Run `ai-memory dream --mode deep --apply`."
        )

    if pending_threshold > 0 and pending >= pending_threshold:
        warnings.append(
            f"{pending} pending/needs-review captures exceed the threshold "
            f"({pending_threshold}; MEMORY_FABRIC_PENDING_REVIEW_WARN). "
            "Drain them with `ai-memory review --list` / `--promote`."
        )
