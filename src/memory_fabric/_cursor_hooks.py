"""Install and repair managed Cursor lifecycle hooks."""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import shlex
from pathlib import Path
from typing import Any

from memory_fabric._hook_config import _is_managed_command, _read_config_or_backup
from memory_fabric.clients import resolve_cli_binary
from memory_fabric.contracts import HookInstallResult
from memory_fabric.installer import _unified_diff
from memory_fabric.locking import locked_file

# --- cursor: sessionStart / stop / preCompact / preToolUse / beforeReadFile --
# Verified 2026-08-15 against https://cursor.com/docs/hooks (schema version 1).
# Project file: <root>/.cursor/hooks.json. Events are camelCase. Command hooks
# receive JSON on stdin and return JSON on stdout. Exit 2 blocks; other non-zero
# exits fail open. `stop` accepts `loop_limit` so a stubborn agent cannot be
# trapped in a journal retry loop. `preToolUse` + `beforeReadFile` deny raw
# file-tool access to `.ai-memory/` (except steering) and redirect to MCP.

_CURSOR_EVENTS = {
    "sessionStart": "cursor-start",
    "stop": "cursor-stop",
    "preCompact": "cursor-precompact",
    "preToolUse": "cursor-guard",
    "beforeReadFile": "cursor-guard",
}
CURSOR_HOOK_ACTIONS = tuple(dict.fromkeys(_CURSOR_EVENTS.values()))
_WINDOWS_HOOK_PREFIX = "powershell.exe -NoProfile -NonInteractive -EncodedCommand "
_WINDOWS_HOOK_START = "$ErrorActionPreference = 'Stop'\ntry {\n    & "
_WINDOWS_HOOK_END = (
    "\n    exit $LASTEXITCODE\n} catch {\n"
    "    [Console]::Error.WriteLine('Memory Fabric hook could not start: ' + $_.Exception.Message)\n"
    "    exit 0\n}\n"
)


def _cursor_command(cli_bin: str, cwd: str, action: str) -> str:
    args = [cli_bin, "--cwd", cwd, "hook-run", action]
    if os.name != "nt":
        return shlex.join(args)
    # EncodedCommand keeps argv quoting and exit propagation independent of
    # whether Cursor launches through PowerShell, cmd.exe, or Git's sh.
    quoted = " ".join("'" + arg.replace("'", "''") + "'" for arg in args)
    script = _WINDOWS_HOOK_START + quoted + _WINDOWS_HOOK_END
    return _WINDOWS_HOOK_PREFIX + base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def _cursor_hook_is_managed(entry: Any, action: str) -> bool:
    if not isinstance(entry, dict) or not isinstance(command := entry.get("command"), str):
        return False
    if _is_managed_command(command):
        return True
    if command.startswith(_WINDOWS_HOOK_PREFIX):
        try:
            script = base64.b64decode(command[len(_WINDOWS_HOOK_PREFIX) :], validate=True).decode(
                "utf-16-le"
            )
        except (binascii.Error, UnicodeError):
            return False
        if not script.startswith(_WINDOWS_HOOK_START) or not script.endswith(_WINDOWS_HOOK_END):
            return False
        argv = script[len(_WINDOWS_HOOK_START) : -len(_WINDOWS_HOOK_END)]
        match = re.fullmatch(r"'(?:[^']|'')+' '--cwd' '(?:[^']|'')+' 'hook-run' '([a-z-]+)'", argv)
        return match is not None and match[1] == action
    try:
        args = shlex.split(command)
    except ValueError:
        return False
    return len(args) == 5 and args[1] == "--cwd" and args[3:] == ["hook-run", action]


def _build_cursor_managed_hooks(cli_bin: str, cwd_abs: str) -> dict[str, list[dict[str, Any]]]:
    managed: dict[str, list[dict[str, Any]]] = {
        event: [{"command": _cursor_command(cli_bin, cwd_abs, action)}]
        for event, action in _CURSOR_EVENTS.items()
    }
    managed["stop"][0]["loop_limit"] = 5
    managed["preToolUse"][0]["matcher"] = "Write|StrReplace|Delete|Edit"
    return managed


def _merge_cursor_hooks(
    config: dict[str, Any], managed: dict[str, list[dict[str, Any]]]
) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    new_config = dict(config)
    new_config["version"] = 1
    hooks_root = dict(new_config.get("hooks") or {})
    for event, entries in managed.items():
        raw_existing = hooks_root.get(event, [])
        if not isinstance(raw_existing, list):
            warnings.append(f"{event} in existing .cursor/hooks.json was not a list; replacing.")
            raw_existing = []
        kept = []
        replaced = False
        for entry in raw_existing:
            if _cursor_hook_is_managed(entry, _CURSOR_EVENTS[event]):
                if not replaced:
                    kept.extend(entries)
                    replaced = True
            else:
                kept.append(entry)
        if not replaced:
            kept.extend(entries)
        hooks_root[event] = kept
    new_config["hooks"] = hooks_root
    return new_config, warnings


def _remove_cursor_hooks(config: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    if "hooks" not in config or not isinstance(config["hooks"], dict):
        return config, False
    new_config = dict(config)
    hooks_root = dict(new_config["hooks"])
    removed_any = False
    for event, action in _CURSOR_EVENTS.items():
        raw = hooks_root.get(event)
        if not isinstance(raw, list):
            continue
        kept = []
        for h in raw:
            if _cursor_hook_is_managed(h, action):
                removed_any = True
                continue
            kept.append(h)
        if kept:
            hooks_root[event] = kept
        else:
            hooks_root.pop(event, None)
    if hooks_root:
        new_config["hooks"] = hooks_root
    else:
        new_config.pop("hooks", None)
    return new_config, removed_any


def _install_cursor_hooks(
    cwd: Path, *, dry_run: bool = False, uninstall: bool = False
) -> HookInstallResult:
    path = cwd / ".cursor" / "hooks.json"
    if dry_run:
        return _update_cursor_hooks(cwd, path, dry_run=True, uninstall=uninstall)
    with locked_file(path):
        return _update_cursor_hooks(cwd, path, dry_run=False, uninstall=uninstall)


def repair_cursor_hooks(cwd: Path, *, dry_run: bool) -> HookInstallResult | None:
    path = cwd / ".cursor" / "hooks.json"
    if not path.is_file():
        return None
    if dry_run:
        return _update_cursor_hooks(cwd, path, dry_run=True, repair_only=True)
    with locked_file(path):
        return _update_cursor_hooks(cwd, path, dry_run=False, repair_only=True)


def _update_cursor_hooks(
    cwd: Path, path: Path, *, dry_run: bool, uninstall: bool = False, repair_only: bool = False
) -> HookInstallResult:
    warnings: list[str] = []
    config, old_text, failure = _read_config_or_backup(path, "cursor", dry_run=dry_run)
    if failure is not None:
        failure["warnings"] = [*failure["warnings"], *warnings]
        return failure
    if not isinstance(config, dict) or not isinstance(hooks := config.get("hooks", {}), dict):
        return {
            "client": "cursor",
            "ok": False,
            "supported": True,
            "changed": False,
            "path": str(path),
            "diff": "",
            "backup_path": "",
            "warnings": [f"{path}: expected an object with a hooks object; left it unchanged."],
        }
    if malformed := [
        event for event in _CURSOR_EVENTS if not isinstance(hooks.get(event, []), list)
    ]:
        return {
            "client": "cursor",
            "ok": False,
            "supported": True,
            "changed": False,
            "path": str(path),
            "diff": "",
            "backup_path": "",
            "warnings": [f"{path}: expected hook lists for {', '.join(malformed)}."],
        }
    stripped, removed = _remove_cursor_hooks(config)
    if repair_only and not removed:
        return {
            "client": "cursor",
            "ok": True,
            "supported": True,
            "changed": False,
            "path": str(path),
            "diff": "",
            "backup_path": "",
            "warnings": [],
        }

    if uninstall:
        if removed:
            new_text = json.dumps(stripped, indent=2, ensure_ascii=False) + "\n"
            changed = True
        else:
            warnings.append(f"No memory-fabric hooks found in {path}; nothing to remove.")
            new_text = old_text
            changed = False
    else:
        cli_bin, bin_warning = resolve_cli_binary()
        if bin_warning:
            warnings.append(bin_warning)
        managed = _build_cursor_managed_hooks(cli_bin, str(cwd))
        new_config, merge_warnings = _merge_cursor_hooks(config, managed)
        warnings.extend(merge_warnings)
        new_text = json.dumps(new_config, indent=2, ensure_ascii=False) + "\n"
        changed = new_config != config
        if not changed:
            new_text = old_text

    if changed and not dry_run:
        path.write_text(new_text, encoding="utf-8")
    return {
        "client": "cursor",
        "ok": True,
        "changed": changed,
        "supported": True,
        "path": str(path),
        "diff": _unified_diff(old_text, new_text, str(path)) if dry_run else "",
        "backup_path": "",
        "warnings": warnings,
    }
