"""Command line interface for Memory Fabric."""

from __future__ import annotations

import argparse
from typing import Any, NoReturn

from memory_fabric.version import __version__


def _json_flag_parent() -> argparse.ArgumentParser:
    """Parent parser letting every subcommand accept a trailing `--json`.

    `ai-memory doctor --json` used to be a parse error because `--json` only
    existed on the top-level parser, which reads as arbitrary to anyone who has
    used any other CLI. `SUPPRESS` as the default is load-bearing: argparse
    parses a subcommand into its own namespace and copies every attribute over
    the outer one, so a plain `store_true` default would reset the global form
    (`ai-memory --json doctor`) back to False. Suppressed defaults are simply
    absent from the sub-namespace unless the flag is actually given.
    """
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--json", action="store_true", default=argparse.SUPPRESS, help="Print JSON output"
    )
    return common


class _DigestParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise argparse.ArgumentError(None, message)


def _is_digest_invocation(argv: list[str]) -> bool:
    arguments = iter(argv)
    for argument in arguments:
        if argument == "digest":
            return True
        if argument == "--cwd":
            next(arguments, None)
        elif argument not in ("--json", "--debug-llm") and not argument.startswith("--cwd="):
            return False
    return False


def parse_cli_args(argv: list[str]) -> tuple[argparse.ArgumentParser, argparse.Namespace]:
    if argv == ["--version"] or _is_digest_invocation(argv):
        parser = build_parser(digest_only=True)
        try:
            return parser, parser.parse_args(argv)
        except argparse.ArgumentError:
            pass  # The full parser supplies the usual error and usage text.
    parser = build_parser()
    return parser, parser.parse_args(argv)


def build_parser(*, digest_only: bool = False) -> argparse.ArgumentParser:
    parser_type = _DigestParser if digest_only else argparse.ArgumentParser
    parser = parser_type(prog="ai-memory", description="Memory Fabric CLI")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--cwd", default=".", help="Project working directory")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    parser.add_argument(
        "--debug-llm", action="store_true", help="Enable LLM prompt and response logging"
    )

    common = _json_flag_parent()
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_command(name: str, **kwargs: Any) -> argparse.ArgumentParser:
        """Register a subcommand that also accepts a trailing `--json`."""
        return subparsers.add_parser(name, parents=[common], **kwargs)

    digest_parser = add_command("digest", help="Summarize recent memory as Markdown")
    digest_parser.add_argument("--since", default="7d", help="Day count (7d) or date (YYYY-MM-DD)")
    digest_parser.add_argument("--out", help="Write the Markdown to a file")
    if digest_only:
        return parser

    from memory_fabric.client_hooks import CURSOR_HOOK_ACTIONS
    from memory_fabric.clients import CLIENTS
    from memory_fabric.diary import LEVELS as DIARY_LEVELS

    add_command("view", help="Generate the offline HTML memory viewer")

    bootstrap_parser = add_command("bootstrap", help="Draft project steering from repository files")
    bootstrap_parser.add_argument(
        "--apply", action="store_true", help="Fill missing or stock steering"
    )

    init_parser = add_command("init", help="Create .ai-memory scaffolding")
    init_parser.add_argument(
        "--install-hooks", action="store_true", help="Install opt-in git hooks"
    )
    init_parser.add_argument(
        "--merge-driver",
        action="store_true",
        help="Register the semantic git merge driver for .ai-memory/**/*.md (per-clone; re-run after every fresh clone)",
    )
    init_parser.add_argument(
        "--memory-prompt", default=None, help="Steering instructions for agent memory capture"
    )
    add_command("status", help="Show memory status and capture stats")
    upgrade_parser = add_command(
        "upgrade-workspace", help="Repair managed workspace hooks, rules, and generated views"
    )
    upgrade_parser.add_argument(
        "--dry-run", action="store_true", help="Report repairs without writing"
    )
    upgrade_parser.add_argument("--scan-dir", help="Scan immediate initialized child workspaces")
    doctor_parser = add_command("doctor", help="Validate memory files and environment")
    doctor_parser.add_argument(
        "--offline",
        action="store_true",
        help="Skip the (best-effort, 2s timeout) PyPI version-drift check",
    )

    verify_parser = add_command(
        "verify", help="Check evidence citations still resolve (self-verifying memory)"
    )
    verify_mode = verify_parser.add_mutually_exclusive_group()
    verify_mode.add_argument(
        "--check",
        "--no-mark",
        dest="apply",
        action="store_false",
        default=False,
        help="Report missing targets and stale lines without changing files (default)",
    )
    verify_mode.add_argument(
        "--apply",
        dest="apply",
        action="store_true",
        help="Update evidence markers and withhold affected generated views until rebuilt",
    )

    failure_parser = add_command(
        "failure", help="Record an error -> fix pair (deduplicated by normalized error text)"
    )
    failure_parser.add_argument("--error", required=True, help="Error message/symptom")
    failure_parser.add_argument("--fix", required=True, help="What fixed it")
    failure_parser.add_argument("--tags", default="", help="Comma-separated extra tags")

    merge_driver_parser = add_command(
        "merge-driver",
        help="Git merge driver backend (invoked by git itself, not meant for direct use)",
    )
    merge_driver_parser.add_argument("ancestor", help="Path to the common-ancestor version (%%O)")
    merge_driver_parser.add_argument(
        "ours", help="Path to our version; result is written here (%%A)"
    )
    merge_driver_parser.add_argument("theirs", help="Path to their version (%%B)")
    merge_driver_parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help="Real pathname being merged (%%P); optional, for clones registered before it was passed",
    )

    resolve_conflicts_parser = add_command(
        "resolve-conflicts",
        help="Resolve conflicted .ai-memory files of an in-progress merge and stage them",
    )
    resolve_conflicts_parser.add_argument(
        "--all",
        action="store_true",
        help="Also attempt non-.ai-memory conflicted files (they are skipped by default)",
    )

    capture_parser = add_command(
        "capture", help="Record a commit as episodic memory (passive capture)"
    )
    capture_parser.add_argument(
        "--commit", default="HEAD", help="Commit to capture (default: HEAD)"
    )
    capture_parser.add_argument(
        "--no-filter",
        action="store_true",
        help="Also capture noise commits (merges, [bot] authors, chore:/style:/ci:/"
        "build(deps) prefixes, lockfile-only changes) that are skipped by default",
    )
    session_start_parser = add_command(
        "session-start", help="Mark session start (for client SessionStart hooks)"
    )
    session_start_parser.add_argument(
        "--hook-format",
        choices=["claude-code", "gemini-cli", "codex", "cursor"],
        default=None,
        help="Emit output in a specific client's hook-envelope format instead of "
        "the plain result (e.g. hookSpecificOutput.additionalContext)",
    )
    add_command(
        "guard-journal",
        help="Exit non-zero if no session journal was written (for client Stop hooks)",
    )
    hook_runner = add_command("hook-run", help="Run a managed Cursor hook")
    hook_runner.add_argument("action", choices=CURSOR_HOOK_ACTIONS)
    add_command(
        "hook-guard",
        help="Deny raw file-tool access to .ai-memory/ (Cursor preToolUse / beforeReadFile)",
    )

    install_parser = add_command("install", help="Configure an MCP client to use memory-fabric")
    install_parser.add_argument(
        "--client",
        required=True,
        choices=["all", *CLIENTS.keys()],
        help="Client to configure, or 'all' to detect and configure every installed client",
    )
    install_parser.add_argument(
        "--project",
        action="store_true",
        help="Write project-scoped config instead of global/user config",
    )
    install_parser.add_argument(
        "--dry-run", action="store_true", help="Preview the change without writing"
    )
    install_parser.add_argument(
        "--uninstall", action="store_true", help="Remove the memory-fabric entry only"
    )
    install_parser.add_argument(
        "--server-command",
        default=None,
        help=(
            "Explicit server command to write into the client config (e.g. a full path to "
            "memory-fabric-mcp). Overrides the automatic local-binary/uvx resolution."
        ),
    )
    install_parser.add_argument(
        "--with-hooks",
        action="store_true",
        help="Also wire client lifecycle hooks (SessionStart/Stop/PreCompact enforcement) "
        "if the chosen client has a supported hook adapter",
    )

    dream_parser = add_command("dream", help="Run local memory maintenance")
    dream_parser.add_argument("--mode", choices=["light", "deep"], default="light")
    dream_parser.add_argument(
        "--apply", action="store_true", help="Apply candidate changes to live .ai-memory files"
    )
    dream_parser.add_argument(
        "--llm-rewrite",
        action="store_true",
        help="Generate agent-assisted rewrite tasks from Dreaming output",
    )
    dream_parser.add_argument("--max-rewrite-tasks", type=int, default=5)
    dream_parser.add_argument(
        "--eval", action="store_true", help="Evaluate quality before and after Dreaming"
    )
    dream_parser.add_argument(
        "--llm-review", action="store_true", help="Add optional qualitative LLM review notes"
    )
    dream_parser.add_argument(
        "--if-index-stale",
        action="store_true",
        help="Light-apply only when memory-store/index.md is missing store paths. "
        "Bypasses the light-dream cooldown so a stale index still rebuilds.",
    )

    migrate_parser = add_command(
        "migrate",
        help="Split legacy hand-written sections into memory-store entries (store-first)",
    )
    migrate_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the full plan without writing anything (no snapshot, no entries, no maps)",
    )
    migrate_parser.add_argument(
        "--section",
        action="append",
        default=None,
        help="Migrate only this section (repeatable; default: every legacy hand-written section)",
    )
    migrate_parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Skip LLM naming and use deterministic heading-based names",
    )
    migrate_parser.add_argument(
        "--fix-slugs",
        action="store_true",
        help="Rename accent-mangled store slugs (seção → secao); opt-in, never silent",
    )

    canary_parser = add_command(
        "canary",
        help="Guideline canary: ask a cheap model a known convention (skipped without LLM)",
    )
    canary_parser.add_argument("--prompt", default=None, help="Override the canary prompt")

    bench_parser = add_command(
        "bench",
        help="Coding-memory benchmark: memory-on vs memory-off retrieval (no LLM required)",
    )
    bench_parser.add_argument(
        "--fixture",
        default="builtin",
        help="builtin (original fixture), recall (synthetic field-report cases), or a project path",
    )
    bench_parser.add_argument(
        "--suite",
        default=None,
        help="YAML/JSON task file ({query, expected_store_paths}). "
        "Default for a project fixture: .ai-memory/evals/bench.yaml",
    )
    bench_parser.add_argument(
        "--k", type=int, default=5, help="Task context limit and legacy cutoff (default 5)"
    )

    eval_parser = add_command("eval", help="Evaluate memory and Dreaming quality")
    eval_parser.add_argument(
        "--strict-priority-count",
        action="store_true",
        help="Fail memory evaluation at 24 or more high-priority notes",
    )
    eval_parser.add_argument(
        "--llm-review", action="store_true", help="Add optional qualitative LLM review notes"
    )
    eval_parser.add_argument(
        "--dream",
        dest="dream_snapshot",
        help="Evaluate a Dreaming run against a snapshot name or latest",
    )
    eval_parser.add_argument(
        "--no-save", action="store_true", help="Do not save eval reports under .ai-memory/evals"
    )

    query_parser = add_command("query", help="Search memory")
    query_parser.add_argument("query")
    query_parser.add_argument("--max-results", type=int, default=10)
    query_parser.add_argument(
        "--include-related", action="store_true", help="Search linked repositories"
    )

    retrieve_parser = add_command(
        "retrieve", help="Task-scoped context pack with steering, passages, and retrieval status"
    )
    retrieve_parser.add_argument("query", help="Natural-language task query")
    retrieve_parser.add_argument(
        "--files", default="", help="Comma-separated open file paths (includes related failures)"
    )
    retrieve_parser.add_argument("--max-tokens", type=int, default=None)
    retrieve_parser.add_argument(
        "--include-related", action="store_true", help="Search linked repositories"
    )

    review_parser = add_command("review", help="Drain pending/needs-review captures")
    review_parser.add_argument(
        "--list", action="store_true", help="List pending captures (default if no other flag)"
    )
    review_parser.add_argument("--promote", default=None, help="Store path to promote")
    review_parser.add_argument("--to", default=None, help="Destination store path for --promote")
    review_parser.add_argument("--drop", default=None, help="Store path to drop from the queue")

    sync_agents_parser = add_command(
        "sync-agents",
        help="Regenerate per-tool agent instruction files and project directives",
    )
    sync_agents_parser.add_argument(
        "--check",
        action="store_true",
        help="CI drift gate: write nothing, exit 1 if any generated file would change",
    )
    sync_agents_parser.add_argument(
        "--clean-legacy",
        action="store_true",
        help="Remove exact copies of known legacy instruction templates",
    )
    sync_agents_parser.add_argument(
        "--layout",
        choices=("legacy", "hybrid"),
        help="Preview or migrate the project's agent layout",
    )
    sync_agents_parser.add_argument(
        "--delivery",
        action="append",
        default=[],
        metavar="CLIENT=METHOD",
        help="Persist a hybrid client override (repeatable)",
    )
    sync_agents_parser.add_argument(
        "--accept-shared-content",
        action="store_true",
        help="Allow reviewed handwritten AGENTS.md text to reach additional clients",
    )
    sync_agents_parser.add_argument(
        "--stage-generated",
        action="store_true",
        help="Stage only synchronized paths that had no unstaged edits",
    )
    global_parser = add_command("global", help="Manage user-wide Memory Fabric")
    global_commands = global_parser.add_subparsers(dest="global_command", required=True)
    global_commands.add_parser(
        "init", parents=[_json_flag_parent()], help="Create Tier 0 directives"
    )
    add_command("sync-global", help="Preview local-to-global promotion")

    rollback_parser = add_command("rollback", help="Restore local memory from a snapshot")
    rollback_parser.add_argument(
        "--to", default=None, help="Snapshot name (run with --list to discover valid names)"
    )
    rollback_parser.add_argument(
        "--list", action="store_true", help="List available snapshots and exit"
    )

    clean_parser = add_command("clean", help="Prune old dream snapshots and candidate stores")
    clean_parser.add_argument(
        "--keep-snapshots",
        type=int,
        default=None,
        help="Snapshots to keep, newest first (default 10; env MEMORY_FABRIC_KEEP_SNAPSHOTS)",
    )
    clean_parser.add_argument(
        "--keep-candidates",
        type=int,
        default=None,
        help="Candidate stores to keep, newest first (default 3; env MEMORY_FABRIC_KEEP_CANDIDATES)",
    )
    clean_parser.add_argument(
        "--dry-run", action="store_true", help="Report what would be removed without deleting"
    )

    store_parser = add_command("store", help="Memory store operations")
    store_subs = store_parser.add_subparsers(dest="store_action")

    store_write = store_subs.add_parser("write", parents=[common], help="Write a store file")
    store_write.add_argument(
        "store_path", help="Semantic path (e.g. architecture/decisions/auth-service)"
    )
    store_write.add_argument("--content", required=True, help="Content to write")
    store_write.add_argument("--title", default="", help="Title for the memory")
    store_write.add_argument("--tags", default="", help="Comma-separated tags")
    store_write.add_argument(
        "--priority",
        choices=["high", "medium", "low"],
        default=None,
        help="Omit to keep the existing file's priority (new files default to medium)",
    )
    store_write.add_argument("--mode", choices=["replace", "append"], default="replace")

    store_read = store_subs.add_parser("read", parents=[common], help="Read a store file")
    store_read.add_argument("store_path", help="Semantic path")
    store_read.add_argument("--retry-from", help="Verify a suggestion for this missing reference")

    store_list = store_subs.add_parser("list", parents=[common], help="List store files")
    store_list.add_argument("--prefix", default="", help="Filter by path prefix")
    store_list.add_argument("--tags", default="", help="Comma-separated tags to filter by")
    store_list.add_argument("--max-results", type=int, default=50)

    store_delete = store_subs.add_parser("delete", parents=[common], help="Delete a store file")
    store_delete.add_argument("store_path", help="Semantic path")

    diary_parser = add_command(
        "diary",
        help=(
            "Local field diary (approve|revoke|mute|unmute|status|checkpoint|"
            "pack|analyze|wipe) — off by default, never sent"
        ),
    )
    diary_subs = diary_parser.add_subparsers(dest="diary_action")
    diary_approve_p = diary_subs.add_parser(
        "approve",
        parents=[common],
        help="Approve local recording (human only; nothing is sent)",
    )
    diary_approve_p.add_argument(
        "--level",
        choices=list(DIARY_LEVELS),
        default="counts",
        help="counts = roles and timings; counts+queries also keeps redacted queries",
    )
    diary_approve_p.add_argument(
        "--yes",
        action="store_true",
        help="Skip the [y/N] prompt (still prints what will be recorded)",
    )
    diary_subs.add_parser("revoke", parents=[common], help="Stop recording; keep existing files")
    diary_subs.add_parser("mute", parents=[common], help="Silence the diary in this project")
    diary_subs.add_parser("unmute", parents=[common], help="Undo mute for this project")
    diary_subs.add_parser("status", parents=[common], help="Show approval, level, and diary size")
    diary_subs.add_parser(
        "checkpoint",
        parents=[common],
        help="Write a store-shape snapshot to the field diary (no-op if not approved)",
    )
    diary_pack_p = diary_subs.add_parser(
        "pack",
        parents=[common],
        help="Build a shareable local folder from diary counts (nothing is sent)",
    )
    diary_pack_p.add_argument(
        "--from",
        dest="pack_from",
        default=None,
        help="Inclusive start date YYYY-MM-DD",
    )
    diary_pack_p.add_argument(
        "--to",
        dest="pack_to",
        default=None,
        help="Inclusive end date YYYY-MM-DD",
    )
    diary_pack_p.add_argument(
        "--out",
        dest="pack_out",
        default=None,
        help="Output directory (default: field-packs/field-<UTC stamp>/)",
    )
    diary_analyze_p = diary_subs.add_parser(
        "analyze",
        parents=[common],
        help="Score product signals from a pack or local diary (maintainer)",
    )
    diary_analyze_p.add_argument(
        "--pack",
        dest="analyze_pack",
        default=None,
        help="Pack folder (events.jsonl) or diary-shaped directory",
    )
    diary_analyze_p.add_argument(
        "--diary",
        dest="analyze_diary",
        default=None,
        help="Raw diary directory with events-*.jsonl",
    )
    diary_analyze_p.add_argument(
        "--project",
        dest="analyze_project",
        default=None,
        help="Limit to one project_id hash",
    )
    diary_prune_p = diary_subs.add_parser(
        "prune-ephemeral",
        parents=[common],
        help="Preview low-volume diary projects or remove explicitly selected IDs",
    )
    diary_prune_p.add_argument("--apply", action="store_true", help="Remove selected projects")
    diary_prune_p.add_argument(
        "--project", action="append", help="Project ID to select (repeatable)"
    )
    diary_wipe_p = diary_subs.add_parser(
        "wipe", parents=[common], help="Delete the local diary and field packs"
    )
    diary_wipe_p.add_argument(
        "--yes",
        action="store_true",
        help="Skip the [y/N] prompt",
    )

    return parser
