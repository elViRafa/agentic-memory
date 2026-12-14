"""Project-local delivery policy. No client detection or machine-dependent output."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from memory_fabric.paths import local_memory_dir


@dataclass(frozen=True)
class Client:
    path: str
    default: str
    allowed: tuple[str, ...]
    directives: str | None = None


# Keep existing fallback files until the corresponding real-client smoke test passes.
CLIENTS = {
    "codex": Client("AGENTS.md", "native", ("native",)),
    "claude": Client("CLAUDE.md", "standalone", ("import", "standalone")),
    "gemini": Client("GEMINI.md", "import", ("import", "standalone")),
    "copilot": Client(".github/copilot-instructions.md", "standalone", ("standalone",)),
    "cursor": Client(
        ".cursor/rules/memory-fabric.mdc",
        "standalone",
        ("native", "standalone"),
        ".cursor/rules/project-directives.mdc",
    ),
    "windsurf": Client(
        ".windsurf/rules/memory-fabric.md",
        "standalone",
        ("standalone",),
        ".windsurf/rules/project-directives.md",
    ),
}


def safe_path(root: Path, path: Path) -> Path:
    current = root
    for part in path.relative_to(root).parts:
        current /= part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise ValueError(f"Refusing linked output path: {current}")
    if path.resolve() != path:
        raise ValueError(f"Refusing linked output path: {path}")
    return path


def _edit(text: str, table: str, key: str, value: str) -> str:
    """Change one scalar without reserializing comments or unrelated TOML."""
    original = tomllib.loads(text)
    target = original
    for segment in table.split("."):
        target = target.setdefault(segment, {})
        if not isinstance(target, dict):
            raise ValueError(f"Expected [{table}] table in config.toml")
    if target.get(key) == value:
        return text
    target[key] = value
    nl = "\r\n" if "\r\n" in text else "\n"
    header = re.search(r"(?m)^[ \t]*\[" + re.escape(table) + r"\][ \t]*(?:#.*)?\r?$", text)
    setting = f'{key} = "{value}"'
    if not header:
        edited = text + (nl if text else "") + f"[{table}]{nl}{setting}{nl}"
    else:
        start = header.end()
        tail = text[start:]
        boundary = re.search(r"(?m)^[ \t]*\[", tail)
        body = tail[: boundary.start() if boundary else len(tail)]
        match = re.search(
            r"(?m)^([ \t]*" + re.escape(key) + r"""[ \t]*=[ \t]*)("[^"\n]*"|'[^'\n]*')""", body
        )
        if match:
            edited = text[: start + match.start(2)] + f'"{value}"' + text[start + match.end(2) :]
        else:
            edited = text[:start].removesuffix("\r") + nl + setting + tail
    if tomllib.loads(edited) != original:
        raise ValueError(f"Cannot safely edit [{table}].{key} in config.toml")
    return edited


def policy(
    root: Path, layout: str | None, overrides: dict[str, str] | None, fresh: bool
) -> tuple[str, str, dict[str, str], str, str]:
    path = safe_path(root, local_memory_dir(root) / "config.toml")
    raw = path.read_bytes().decode() if path.exists() else ""
    settings = tomllib.loads(raw).get("agents", {})
    if not isinstance(settings, dict) or not isinstance(settings.get("delivery", {}), dict):
        raise ValueError("Expected [agents] and [agents.delivery] tables")
    before = settings.get("layout", "legacy")
    selected = layout or settings.get("layout", "hybrid" if fresh else "legacy")
    if before not in ("legacy", "hybrid") or selected not in ("legacy", "hybrid"):
        raise ValueError("agents.layout must be legacy or hybrid")
    if overrides and selected != "hybrid":
        raise ValueError("Delivery overrides require --layout hybrid")
    choices = {**settings.get("delivery", {}), **(overrides or {})}
    for name, method in choices.items():
        if name not in CLIENTS or method not in CLIENTS[name].allowed:
            raise ValueError(f"Unsupported agent delivery: {name}={method}")
    methods = {name: choices.get(name, client.default) for name, client in CLIENTS.items()}
    if selected == "legacy":
        methods = {
            name: "standalone" if name != "codex" else "native"
            for name in CLIENTS
            if name != "gemini"
        }
    updated = raw
    if layout or fresh:
        updated = _edit(raw, "agents", "layout", selected)
    for name, method in (overrides or {}).items():
        updated = _edit(updated, "agents.delivery", name, method)
    return before, selected, methods, raw, updated
