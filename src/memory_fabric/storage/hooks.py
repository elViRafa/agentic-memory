"""Install and reconcile managed Git hook blocks."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from memory_fabric.clients import resolve_cli_binary

# Git hooks: the block between these markers is owned by Memory Fabric and is
# replaced wholesale on re-init, so `ai-memory init --install-hooks` upgrades
# stale hooks (e.g. after a venv move) without duplicating lines.
_HOOK_BLOCK_START = "# >>> memory-fabric >>>"
_HOOK_BLOCK_END = "# <<< memory-fabric <<<"

# Unmarked lines written by installers before v0.7.1; stripped on upgrade.
_LEGACY_HOOK_LINES = {
    "# Added by Memory Fabric installer",
    'echo "Running Memory Fabric capture + Dreaming..."',
    "ai-memory capture || true",
    "ai-memory dream --mode light --apply || true",
    "python -m memory_fabric.cli dream --mode light --apply || true",
    "python -m memory_fabric.cli sync-agents || true",
    "# (Invoked via python -m memory_fabric.cli above)",
    'echo "Running Memory Fabric Dreaming..."',
    'echo "Syncing Memory Fabric Agent Rules..."',
    "ai-memory sync-agents || true",
    "git add .agents/rules/ .cursor/rules/memory-fabric.mdc .windsurf/rules/memory-fabric.md CLAUDE.md .github/copilot-instructions.md 2>/dev/null || true",
}


def _build_hook_block(bin_path: str, inner_lines: list[str]) -> str:
    escaped = re.sub(r'([\\"$\x60])', r"\\\1", bin_path)
    lines = [
        _HOOK_BLOCK_START,
        f'MEMORY_FABRIC_BIN="{escaped}"',
        'if ! [ -x "$MEMORY_FABRIC_BIN" ] && ! command -v "$MEMORY_FABRIC_BIN" >/dev/null 2>&1; then',
        '  MEMORY_FABRIC_BIN="ai-memory"',
        "fi",
        'if [ -x "$MEMORY_FABRIC_BIN" ] || command -v "$MEMORY_FABRIC_BIN" >/dev/null 2>&1; then',
        *inner_lines,
        "else",
        '  echo "memory-fabric: hook skipped (ai-memory not found)" >&2',
        "fi",
        _HOOK_BLOCK_END,
    ]
    return "\n".join(lines)


def _splice_hook_block(lines: list[str], block_lines: list[str]) -> tuple[list[str], bool]:
    """Replace an existing marked block in-place; report whether one was found."""
    out: list[str] = []
    i = 0
    replaced = False
    while i < len(lines):
        if lines[i].strip() == _HOOK_BLOCK_START and not replaced:
            j = i + 1
            while j < len(lines) and lines[j].strip() != _HOOK_BLOCK_END:
                j += 1
            out.extend(block_lines)
            i = j + 1
            replaced = True
        else:
            out.append(lines[i])
            i += 1
    return out, replaced


def _git_hook_is_managed(comment: str, lines: list[str]) -> bool:
    return any(
        line.strip() in {_HOOK_BLOCK_START, "# Added by Memory Fabric installer", f"# {comment}"}
        for line in lines
    )


def _git_hook_replacement(original: str, comment: str, block: str) -> str:
    if not original:
        return f"#!/bin/sh\n# {comment}\n{block}\n"
    lines = original.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == _HOOK_BLOCK_START]
    ends = [i for i, line in enumerate(lines) if line.strip() == _HOOK_BLOCK_END]
    if (starts or ends) and (len(starts) != 1 or len(ends) != 1 or starts[0] > ends[0]):
        raise ValueError("Invalid Memory Fabric hook markers; repair them before upgrading.")
    if _git_hook_is_managed(comment, lines):
        lines = [ln for ln in lines if ln.strip() not in _LEGACY_HOOK_LINES]
    lines, replaced = _splice_hook_block(lines, block.splitlines())
    if not replaced:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(block.splitlines())
    return "\n".join(lines) + "\n"


def sync_git_hooks(
    root: Path, *, repair_only: bool = False, dry_run: bool = False
) -> tuple[list[str], list[str]]:
    """Install or repair the owned blocks in this clone's default Git hooks."""
    hooks_dir = root / ".git" / "hooks"
    if not hooks_dir.parent.is_dir():
        return [], [
            "Git repository not found; hooks were not installed."
        ] if not repair_only else []
    if repair_only:
        config = subprocess.run(
            ["git", "config", "--get", "core.hooksPath"], cwd=root, capture_output=True, check=False
        )
        if config.returncode == 0 and config.stdout.strip():
            return [], ["Git uses core.hooksPath; review hooks at the configured path."]
    cli_bin, bin_warning = resolve_cli_binary()
    changed: list[str] = []
    warnings = [bin_warning] if bin_warning else []
    actions = {
        # Post-commit captures only. Dream rewrites tracked views and would
        # keep the working tree dirty after every commit.
        "post-commit": [
            '  echo "Running Memory Fabric capture..."',
            '  "$MEMORY_FABRIC_BIN" capture || echo "memory-fabric: capture failed (non-fatal)" >&2',
        ],
        "pre-commit": [
            '  echo "Syncing Memory Fabric Agent Rules..."',
            '  "$MEMORY_FABRIC_BIN" sync-agents || echo "memory-fabric: sync-agents failed (non-fatal)" >&2',
            "  git add -A .agents/rules/ .cursor/rules/ .windsurf/rules/ AGENTS.md CLAUDE.md .github/copilot-instructions.md 2>/dev/null || true",
        ],
    }
    for name, commands in actions.items():
        path = hooks_dir / name
        comment = f"Memory Fabric {name} hook"
        original = path.read_text(encoding="utf-8") if path.is_file() else ""
        if repair_only and not _git_hook_is_managed(comment, original.splitlines()):
            continue
        block = _build_hook_block(cli_bin, commands)
        updated = _git_hook_replacement(original, comment, block)
        executable = os.name == "nt" or (path.is_file() and os.access(path, os.X_OK))
        if updated == original and executable:
            continue
        changed.append(str(path))
        if not dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            if updated != original:
                path.write_text(updated, encoding="utf-8", newline="\n")
            if os.name != "nt" and not executable:
                path.chmod(path.stat().st_mode | 0o111)
    return changed, warnings
