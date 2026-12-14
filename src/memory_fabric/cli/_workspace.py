"""Command line interface for Memory Fabric."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from memory_fabric.cli._output import _print_result
from memory_fabric.client_hooks import install_hooks
from memory_fabric.hook_runner import session_start_context
from memory_fabric.installer import install, install_all
from memory_fabric.merge_driver import (
    ensure_merge_driver_registered,
    install_merge_driver,
    resolve_unmerged,
)
from memory_fabric.paths import local_memory_dir
from memory_fabric.storage import (
    capture_commit,
    doctor,
    guard_journal,
    initialize_memory_fabric,
    mark_session_start,
    propose_memory_patch,
    status,
    sync_agent_rules,
    verify_evidence,
    write_failure_memory,
)

# Clients whose SessionStart hook reads a hookSpecificOutput.additionalContext
# JSON envelope on stdout (exit 0) — currently byte-identical across both,
# verified independently against each client's own docs. Split into separate
# builders here the moment either schema diverges; don't assume it stays true.
_SESSION_START_JSON_HOOK_FORMATS = frozenset({"claude-code", "gemini-cli", "codex", "cursor"})


def run(args: argparse.Namespace, cwd: str, parser: argparse.ArgumentParser) -> int:
    if args.command == "init":
        init_result = initialize_memory_fabric(
            cwd,
            install_hooks=args.install_hooks,
            memory_prompt=args.memory_prompt,
        )
        if args.merge_driver:
            merge_driver_result = install_merge_driver(cwd)
            init_result["warnings"] = list(init_result.get("warnings", [])) + [
                f"merge-driver: {w}" for w in merge_driver_result["warnings"]
            ]
            if merge_driver_result["gitattributes_changed"]:
                init_result["files_created"] = [
                    *list(init_result.get("files_created", [])),
                    str(Path(cwd) / ".gitattributes"),
                ]
        elif ensure_merge_driver_registered(cwd):
            # Fresh clone of a repo that already committed the
            # `.gitattributes` line: registering the local half here is what
            # keeps a team's memory files merging instead of conflicting.
            init_result["warnings"] = [
                *list(init_result.get("warnings", [])),
                "merge-driver: this repo declares the Memory Fabric merge driver in "
                ".gitattributes; registered it in this clone.",
            ]
        _print_result(init_result, args.json)
        return 0

    if args.command == "status":
        _print_result(status(cwd), args.json)
        return 0

    if args.command == "capture":
        capture_result = capture_commit(cwd, commit=args.commit, apply_filter=not args.no_filter)
        _print_result(capture_result, args.json)
        return 0

    if args.command == "session-start":
        mark_result = mark_session_start(cwd, client=args.hook_format)
        additional_context = session_start_context(cwd)
        if args.hook_format == "cursor":
            print(json.dumps({"additional_context": additional_context}))
            return 0
        if args.hook_format in _SESSION_START_JSON_HOOK_FORMATS:
            # Claude Code's, Gemini CLI's, and Codex's SessionStart hooks all
            # parse stdout as JSON on exit 0 and inject
            # hookSpecificOutput.additionalContext into the session — the
            # same envelope shape on all three (Gemini CLI's and Codex's hook
            # schemas are both explicitly modeled on Claude Code's, confirmed
            # from Codex's own source) — a different shape than our plain
            # result dict, so this bypasses _print_result entirely rather
            # than being folded into the generic output path.
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "SessionStart",
                            "additionalContext": additional_context,
                        }
                    }
                )
            )
            return 0
        _print_result(mark_result, args.json)
        return 0

    if args.command == "guard-journal":
        guard_result = guard_journal(cwd)
        _print_result(guard_result, args.json)
        # Exit 2 (not 1) so a client Stop hook can distinguish "block the
        # stop" from an operational error, and surface the reason. Claude
        # Code (and hook conventions generally) read the block reason from
        # stderr on a plain exit 2, not stdout — printing only to stdout
        # above is silent to the very hook this command exists for.
        if not guard_result["ok"]:
            print(guard_result["reason"], file=sys.stderr)
            return 2
        return 0

    if args.command == "upgrade-workspace":
        from memory_fabric.storage.upgrade import upgrade_workspaces

        result = asyncio.run(upgrade_workspaces(cwd, scan_dir=args.scan_dir, dry_run=args.dry_run))
        _print_result(result, args.json)
        return 0 if result["ok"] else 1

    if args.command == "doctor":
        doctor_result = doctor(cwd, check_network=not getattr(args, "offline", False))
        _print_result(doctor_result, args.json)
        return 0 if doctor_result["ok"] else 1

    if args.command == "resolve-conflicts":
        resolution = resolve_unmerged(cwd, memory_only=not args.all)
        _print_result(resolution, args.json)
        # Non-zero when anything was left for a human: the merge is still
        # in progress and `git commit` must not be treated as safe to run.
        return 0 if resolution["ok"] else 1

    if args.command == "verify":
        verify_result = verify_evidence(cwd, mark_broken=args.apply)
        _print_result(verify_result, args.json)
        return 0 if verify_result["ok"] else 1

    if args.command == "failure":
        tag_list = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else None
        failure_result = write_failure_memory(
            cwd, error_summary=args.error, fix_summary=args.fix, tags=tag_list
        )
        _print_result(failure_result, args.json)
        return 0

    if args.command == "install":
        if args.client == "all":
            install_all_result = install_all(
                cwd,
                project=args.project,
                dry_run=args.dry_run,
                uninstall=args.uninstall,
                server_command=args.server_command,
            )
            if args.with_hooks:
                install_all_result["warnings"] = [
                    *install_all_result["warnings"],
                    "--with-hooks is only supported together with a single --client for "
                    "now (e.g. --client claude-code --with-hooks); skipped for --client all.",
                ]
            _print_result(install_all_result, args.json)
            return 0 if all(r["ok"] for r in install_all_result["results"]) else 1
        install_result = install(
            cwd,
            args.client,
            project=args.project,
            dry_run=args.dry_run,
            uninstall=args.uninstall,
            server_command=args.server_command,
        )
        combined_result: dict[str, Any] = dict(install_result)
        ok = install_result["ok"]
        if args.with_hooks:
            hook_result = install_hooks(
                cwd, args.client, dry_run=args.dry_run, uninstall=args.uninstall
            )
            combined_result["hooks"] = hook_result
            ok = ok and hook_result["ok"]
        _print_result(combined_result, args.json)
        return 0 if ok else 1

    if args.command == "hook-guard":
        from memory_fabric.storage.hook_guard import run_hook_guard

        code, hook_payload = run_hook_guard(cwd)
        print(hook_payload)
        return code

    if args.command == "sync-agents":
        delivery = {}
        for option in args.delivery:
            name, _, method = option.partition("=")
            delivery[name] = method
        sync_result = sync_agent_rules(
            cwd,
            check=args.check,
            clean_legacy=args.clean_legacy,
            layout=args.layout,
            delivery=delivery,
            accept_shared_content=args.accept_shared_content,
            stage=args.stage_generated,
        )
        _print_result(sync_result, args.json)
        return 0 if sync_result.get("success") else 1

    if args.command == "global":
        from memory_fabric.storage.global_memory import initialize_global_memory

        _print_result(initialize_global_memory(), args.json)
        return 0

    if args.command == "sync-global":
        memory_dir = local_memory_dir(cwd)
        if not args.json and sys.stdin.isatty() and memory_dir.exists():
            import shutil

            from memory_fabric.locking import locked_file
            from memory_fabric.paths import global_memory_dir
            from memory_fabric.storage import (
                _is_ignored_local_memory_path,
                _iter_markdown_files,
            )

            promoted_count = 0
            local_files = [
                path
                for path in _iter_markdown_files(memory_dir)
                if path.name != "index.md" and not _is_ignored_local_memory_path(memory_dir, path)
            ]

            if not local_files:
                print("No local memory files found to promote.")
                return 0

            print("Interactive Global Memory Sync:")
            print("===============================")
            for path in local_files:
                rel_name = path.name
                choice = (
                    input(f"Promote local/{rel_name} to global/{rel_name}? [y/N]: ").strip().lower()
                )
                if choice in {"y", "yes"}:
                    target_dir = global_memory_dir()
                    target_dir.mkdir(parents=True, exist_ok=True)
                    target_path = target_dir / rel_name

                    action = "copy"
                    if target_path.exists():
                        overwrite = (
                            input(f"  global/{rel_name} already exists. Overwrite? [y/N]: ")
                            .strip()
                            .lower()
                        )
                        if overwrite in {"y", "yes"}:
                            action = "copy"
                        else:
                            append = (
                                input(f"  Append content to global/{rel_name} instead? [y/N]: ")
                                .strip()
                                .lower()
                            )
                            action = "append" if append in {"y", "yes"} else "skip"

                    if action == "copy":
                        with locked_file(target_path):
                            shutil.copy2(path, target_path)
                        print(f"  -> Promoted to {target_path}")
                        promoted_count += 1
                    elif action == "append":
                        from memory_fabric.frontmatter import (
                            dump_frontmatter,
                            parse_frontmatter,
                        )

                        with locked_file(target_path):
                            local_meta, local_body = parse_frontmatter(
                                path.read_text(encoding="utf-8")
                            )
                            global_meta, global_body = parse_frontmatter(
                                target_path.read_text(encoding="utf-8")
                            )
                            new_body = global_body.rstrip() + "\n\n" + local_body.lstrip()
                            global_meta["last_updated"] = local_meta.get("last_updated", "")
                            target_path.write_text(
                                dump_frontmatter(global_meta, new_body), encoding="utf-8"
                            )
                        print(f"  -> Appended to {target_path}")
                        promoted_count += 1
                    else:
                        print(f"  -> Skipped global/{rel_name}")

            print(f"\nSync complete. Promoted {promoted_count} section(s) to global memory.")
            return 0
        else:
            preview = propose_memory_patch(
                cwd,
                "Review local memory for durable rules before manually promoting them to global memory.",
            )
            _print_result(
                {
                    "message": "Global sync is preview-only in v1 when non-interactive or JSON requested. Review local memory before promoting.",
                    "preview": preview,
                },
                args.json,
            )
            return 0

    return 1
