"""Shared ownership and file handling for client hooks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from memory_fabric.contracts import HookInstallResult
from memory_fabric.installer import _backup_file, _unified_diff
from memory_fabric.locking import locked_file

# Trailing shell comment marking a hook command as ours: safe to append after
# any command (including one ending in `|| true`) and lets install/uninstall
# find and update/remove exactly our own entries without touching hooks a
# user added by hand for the same event/matcher. Shared across every adapter.
_MANAGED_MARKER = "# memory-fabric-managed"


def _is_managed_command(command: Any) -> bool:
    return isinstance(command, str) and command.rstrip().endswith(_MANAGED_MARKER)


# --- shared JSON safe-write scaffolding, used by every adapter below ---------------
# Same read/parse/backup-on-malformed-JSON/dry-run-diff/write-if-changed shape as
# installer.py's `_install_json`, reused here rather than re-implemented per client.


def _read_config_or_backup(
    path: Path, client: str, *, dry_run: bool
) -> tuple[dict[str, Any] | None, str, HookInstallResult | None]:
    """Read+parse a JSON hook config, or back it up and report a failure result.

    Returns ``(config, old_text, None)`` on success, or ``(None, "", failure)``
    if the existing file is malformed — the caller returns ``failure`` as-is
    (after adding any of its own warnings) without writing anything.
    """
    old_text = path.read_text(encoding="utf-8") if path.exists() else ""
    try:
        config = json.loads(old_text) if old_text.strip() else {}
    except json.JSONDecodeError as exc:
        backup_path = "" if dry_run else _backup_file(path)
        return (
            None,
            "",
            {
                "client": client,
                "ok": False,
                "changed": False,
                "supported": True,
                "path": str(path),
                "diff": "",
                "backup_path": backup_path,
                "warnings": [
                    f"{path} contains invalid JSON ({exc}); backed up original and aborted."
                ],
            },
        )
    return config, old_text, None


def _finalize_hook_write(
    client: str,
    path: Path,
    old_text: str,
    new_text: str,
    changed: bool,
    *,
    dry_run: bool,
    warnings: list[str],
) -> HookInstallResult:
    diff = _unified_diff(old_text, new_text, str(path)) if dry_run else ""
    if not dry_run and changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        with locked_file(path):
            path.write_text(new_text, encoding="utf-8")
    return {
        "client": client,
        "ok": True,
        "changed": changed,
        "supported": True,
        "path": str(path),
        "diff": diff,
        "backup_path": "",
        "warnings": warnings,
    }
