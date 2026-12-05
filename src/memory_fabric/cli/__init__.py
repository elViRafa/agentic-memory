"""Command-line entry points for Memory Fabric."""

from __future__ import annotations

import sys
from pathlib import Path

from memory_fabric.cli.parser import build_parser as build_parser
from memory_fabric.cli.parser import parse_cli_args


def _ensure_utf8_output() -> None:
    """Make CLI output UTF-8 regardless of the console code page (P-05).

    Default Windows consoles (cp1252/cp850) corrupt the em-dashes and bullets
    that memory templates legitimately contain into `?`/mojibake. Reconfigure
    stdout/stderr to UTF-8 with errors="replace" so output is correct on
    modern terminals and never crashes on legacy ones. CLI-only on purpose:
    the MCP server's stdio transport must not be touched.
    """
    for stream in (sys.stdout, sys.stderr):
        # `reconfigure` is a TextIOWrapper method, not part of the abstract
        # TextIO type sys.stdout/stderr are typed as — fetch it dynamically so
        # mypy doesn't require narrowing, and so any stream that duck-types
        # TextIOWrapper (e.g. colorama's Windows console wrapper) still works.
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            if (stream.encoding or "").lower().replace("-", "") != "utf8":
                reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_output()
    parser, args = parse_cli_args(sys.argv[1:] if argv is None else argv)

    if args.command == "hook-run":
        from memory_fabric.hook_runner import run_cursor_hook

        return run_cursor_hook(str(Path(args.cwd).expanduser().resolve()), args.action)

    if getattr(args, "debug_llm", False):
        import os

        os.environ["MEMORY_FABRIC_LLM_DEBUG"] = "1"

    cwd = str(Path(args.cwd).expanduser().resolve())

    from memory_fabric.llm import load_env_from_cwd

    load_env_from_cwd(cwd)

    if args.command == "merge-driver":
        # Bypasses the try/except and cwd/env plumbing below: git invokes this
        # directly with absolute temp-file paths, not a project cwd.
        from memory_fabric.merge_driver import run as run_merge_driver

        return run_merge_driver(args.ancestor, args.ours, args.theirs, args.path)

    try:
        if args.command in ("digest", "view", "bootstrap"):
            from memory_fabric.cli._views import run
        elif args.command in (
            "init",
            "status",
            "capture",
            "session-start",
            "guard-journal",
            "upgrade-workspace",
            "doctor",
            "resolve-conflicts",
            "verify",
            "failure",
            "install",
            "hook-guard",
            "sync-agents",
            "global",
            "sync-global",
        ):
            from memory_fabric.cli._workspace import run
        else:
            from memory_fabric.cli._memory import run
        return run(args, cwd, parser)
    except Exception as exc:  # noqa: BLE001 - CLI should surface all operational failures.
        print(f"ai-memory: {exc}", file=sys.stderr)
        return 1
