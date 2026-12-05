"""Repeatable upgrades for initialized Memory Fabric workspaces."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from memory_fabric.client_hooks import repair_cursor_hooks
from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.merge_driver import ensure_merge_driver_registered, merge_driver_status
from memory_fabric.paths import local_memory_dir, project_root
from memory_fabric.storage._shared import (
    STEERING_SECTIONS,
    _index_group_key,
    _is_ignored_local_memory_path,
    _iter_markdown_files,
    _path_to_store_path,
)
from memory_fabric.storage.dream import dream
from memory_fabric.storage.lifecycle import _listed_index_labels, sync_agent_rules, sync_git_hooks
from memory_fabric.storage.maps import category_fingerprint


def _views_are_stale(root: Path) -> bool:
    memory = local_memory_dir(root)
    store = memory / "memory-store"
    index = store / "index.md"
    try:
        _, body = parse_frontmatter(index.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, FrontmatterError):
        return True
    actual = set()
    categories = set()
    for path in _iter_markdown_files(store):
        if path.name == "index.md" or _is_ignored_local_memory_path(memory, path):
            continue
        key = _path_to_store_path(store, path)
        actual.add(_index_group_key(key) or key)
        if len(path.relative_to(store).parts) > 1:
            categories.add(key.split("/", 1)[0])
    if actual != _listed_index_labels(body) or not (memory / "index.md").is_file():
        return True
    for name in sorted(categories - STEERING_SECTIONS):
        try:
            metadata, _ = parse_frontmatter((memory / f"{name}.md").read_text(encoding="utf-8"))
        except (OSError, UnicodeError, FrontmatterError):
            return True
        if metadata.get("store_fingerprint") != category_fingerprint(store, name):
            return True
    return False


async def _upgrade_one(root: Path, *, dry_run: bool) -> dict[str, Any]:
    actions: dict[str, Any] = {}
    warnings: list[str] = []
    errors: list[str] = []
    if not local_memory_dir(root).is_dir():
        return {
            "cwd": str(root),
            "actions": actions,
            "warnings": [],
            "errors": ["Memory Fabric is not initialized in this workspace."],
        }

    try:
        files, hook_warnings = sync_git_hooks(root, repair_only=True, dry_run=dry_run)
        if files:
            actions["git_hooks"] = files
        warnings.extend(hook_warnings)
    except (OSError, ValueError) as exc:
        errors.append(f"Git hooks: {exc}")
    try:
        cursor = repair_cursor_hooks(root, dry_run=dry_run)
        if cursor is not None:
            (warnings if cursor["ok"] else errors).extend(cursor["warnings"])
            if cursor["changed"]:
                actions["cursor_hooks"] = [cursor["path"]]
    except (OSError, ValueError) as exc:
        errors.append(f"Cursor hooks: {exc}")

    cwd = str(root)
    try:
        driver = merge_driver_status(cwd)
        if driver["declared"] and not driver["active"]:
            if dry_run or ensure_merge_driver_registered(cwd):
                actions["merge_driver"] = True
            else:
                errors.append("Could not register the declared Git merge driver.")
    except (OSError, ValueError) as exc:
        errors.append(f"Merge driver: {exc}")

    try:
        sync = sync_agent_rules(cwd, check=dry_run)
        if files := sync["would_change" if dry_run else "synced_files"]:
            actions["agent_rules"] = files
        errors.extend(sync["warnings"])
    except (OSError, ValueError) as exc:
        errors.append(f"Agent rules: {exc}")

    try:
        if _views_are_stale(root):
            if dry_run:
                actions["light_dream"] = True
            else:
                result = await dream(cwd, mode="light", apply=True, ignore_cooldown=True)
                if result["changed"]:
                    actions["light_dream"] = result["affected_files"]
                warnings.extend(result["warnings"])
                if _views_are_stale(root):
                    errors.append("Generated views still need maintenance after light Dream.")
    except (OSError, ValueError, RuntimeError) as exc:
        errors.append(f"Light Dream: {exc}")
    return {"cwd": cwd, "actions": actions, "warnings": warnings, "errors": errors}


async def upgrade_workspaces(
    cwd: str, *, scan_dir: str | None = None, dry_run: bool = False
) -> dict[str, Any]:
    if scan_dir is None:
        roots = [project_root(cwd)]
    else:
        parent = Path(scan_dir).expanduser().resolve()
        roots = [
            child
            for child in sorted(parent.iterdir())
            if child.is_dir()
            and not child.is_symlink()
            and child.resolve() == child
            and local_memory_dir(child).is_dir()
        ]
    reports = [await _upgrade_one(root, dry_run=dry_run) for root in roots]
    return {
        "ok": all(not report["errors"] for report in reports),
        "dry_run": dry_run,
        "workspaces": reports,
    }
