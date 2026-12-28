"""Command line interface for Memory Fabric."""

from __future__ import annotations

import argparse
import asyncio
import sys

from memory_fabric.cli._output import _print_migrate_plan, _print_result
from memory_fabric.contracts import DreamEvalResult, EvalResult
from memory_fabric.diary import (
    APPROVE_NOTICE,
    analyze_diary,
    build_pack,
)
from memory_fabric.diary import (
    approve as diary_approve,
)
from memory_fabric.diary import (
    mute as diary_mute,
)
from memory_fabric.diary import (
    revoke as diary_revoke,
)
from memory_fabric.diary import (
    status as diary_status,
)
from memory_fabric.diary import (
    unmute as diary_unmute,
)
from memory_fabric.diary import (
    wipe as diary_wipe,
)
from memory_fabric.diary.instrument import write_manual_checkpoint
from memory_fabric.diary.prune import prune_ephemeral
from memory_fabric.eval import evaluate_dream_quality, evaluate_memory_fabric
from memory_fabric.storage import (
    delete_memory_store,
    dream,
    keyword_search,
    list_memory_store,
    list_snapshots,
    migrate_memory,
    prune_dream_artifacts,
    read_memory_store,
    rollback,
    write_memory_store,
)
from memory_fabric.storage._read_recovery import MissingStoreRead


def run(args: argparse.Namespace, cwd: str, parser: argparse.ArgumentParser) -> int:
    if args.command == "dream":
        if getattr(args, "if_index_stale", False):
            from memory_fabric.storage.lifecycle import store_index_is_stale

            if not store_index_is_stale(cwd):
                _print_result(
                    {
                        "changed": False,
                        "warnings": ["Index is current; dream skipped."],
                        "snapshot": "",
                        "checked_files": [],
                        "candidate_store": "",
                        "patch_preview": "",
                        "affected_files": [],
                        "consolidation": {
                            "duplicates_found": 0,
                            "lines_removed": 0,
                            "files_touched": [],
                        },
                        "rewrite_tasks": [],
                        "apply_required": False,
                        "redactions": 0,
                    },
                    args.json,
                )
                return 0
            args.mode = "light"
            args.apply = True
        dream_result = asyncio.run(
            dream(
                cwd,
                mode=args.mode,
                apply=args.apply,
                llm_rewrite=args.llm_rewrite,
                max_rewrite_tasks=args.max_rewrite_tasks,
                ignore_cooldown=bool(getattr(args, "if_index_stale", False)),
            )
        )
        if args.eval and args.apply:
            dream_result["evaluation"] = asyncio.run(
                evaluate_dream_quality(
                    cwd,
                    snapshot=dream_result["snapshot"] or "latest",
                    save_report=True,
                    llm_review=args.llm_review,
                )
            )
        elif args.eval and not args.apply:
            dream_result["warnings"].append(
                "Dream evaluation requires --apply because candidate mode does not mutate live memory."
            )
        _print_result(dream_result, args.json)
        return 0

    if args.command == "migrate":
        if getattr(args, "fix_slugs", False):
            from memory_fabric.storage.migrate import fix_mangled_slugs

            _print_result(fix_mangled_slugs(cwd, dry_run=args.dry_run), args.json)
            return 0
        migrate_result = asyncio.run(
            migrate_memory(
                cwd,
                dry_run=args.dry_run,
                sections=args.section,
                use_llm=False if args.no_llm else None,
            )
        )
        if args.json:
            _print_result(migrate_result, True)
        else:
            _print_migrate_plan(migrate_result)
            _print_result({k: v for k, v in migrate_result.items() if k != "plan"}, False)
        return 0

    if args.command == "canary":
        from memory_fabric.eval.canary import run_guideline_canary

        canary_result = asyncio.run(run_guideline_canary(cwd, prompt=args.prompt))
        _print_result(canary_result, args.json)
        if canary_result.get("skipped"):
            return 0
        return 0 if canary_result.get("passed") else 1

    if args.command == "bench":
        from memory_fabric.eval.bench import run_coding_memory_benchmark

        bench_result = run_coding_memory_benchmark(
            cwd,
            fixture=args.fixture,
            suite_path=args.suite,
            k=args.k,
        )
        if args.json:
            payload = {k: v for k, v in bench_result.items() if k != "report_markdown"}
            _print_result(payload, True)
        else:
            print(bench_result["report_markdown"], end="")
        return 0 if bench_result.get("passed") else 1

    if args.command == "eval":
        eval_result: EvalResult | DreamEvalResult
        if args.dream_snapshot:
            eval_result = asyncio.run(
                evaluate_dream_quality(
                    cwd,
                    snapshot=args.dream_snapshot,
                    save_report=not args.no_save,
                    llm_review=args.llm_review,
                )
            )
        else:
            eval_result = asyncio.run(
                evaluate_memory_fabric(
                    cwd,
                    strict_priority_count=args.strict_priority_count,
                    save_report=not args.no_save,
                    llm_review=args.llm_review,
                )
            )
        _print_result(eval_result, args.json)
        return 0 if eval_result["status"] != "fail" else 1

    if args.command == "query":
        query_result = keyword_search(
            cwd, args.query, max_results=args.max_results, include_related=args.include_related
        )
        _print_result(query_result, args.json)
        return 0

    if args.command == "retrieve":
        from memory_fabric.storage.retrieve import context_for_task

        files = [f.strip() for f in (args.files or "").split(",") if f.strip()]
        retrieve_result = context_for_task(
            cwd,
            query=args.query,
            files_open=files or None,
            max_tokens=args.max_tokens,
            include_related=args.include_related,
        )
        _print_result(retrieve_result, args.json)
        return 0

    if args.command == "review":
        from memory_fabric.storage.review import (
            drop_review,
            list_pending_reviews,
            promote_review,
        )

        if args.drop:
            _print_result(drop_review(cwd, args.drop), args.json)
            return 0
        if args.promote:
            _print_result(promote_review(cwd, args.promote, args.to or ""), args.json)
            return 0
        _print_result(list_pending_reviews(cwd), args.json)
        return 0

    if args.command == "rollback":
        if getattr(args, "list", False):
            _print_result({"snapshots": list_snapshots(cwd)}, args.json)
            return 0
        if not args.to:
            print(
                "error: provide --to <snapshot>, or run `ai-memory rollback --list` "
                "to see available snapshots"
            )
            return 1
        rollback_result = rollback(cwd, args.to)
        _print_result(rollback_result, args.json)
        return 0

    if args.command == "clean":
        clean_result = prune_dream_artifacts(
            cwd,
            keep_snapshots=args.keep_snapshots,
            keep_candidates=args.keep_candidates,
            dry_run=args.dry_run,
        )
        _print_result(clean_result, args.json)
        return 0

    if args.command == "store":
        store_action = getattr(args, "store_action", None)
        if store_action == "write":
            tag_list = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else None
            store_write_result = write_memory_store(
                cwd,
                store_path=args.store_path,
                content=args.content,
                title=args.title,
                tags=tag_list,
                priority=args.priority,
                mode=args.mode,
            )
            _print_result(store_write_result, args.json)
            return 0
        elif store_action == "read":
            try:
                store_read_result = read_memory_store(
                    cwd, store_path=args.store_path, retry_from=args.retry_from
                )
            except MissingStoreRead as exc:
                if args.json:
                    _print_result(exc.payload, True)
                else:
                    print(f"ai-memory: {exc.code}: {exc.payload['message']}", file=sys.stderr)
                    for suggestion in exc.suggestions:
                        print(
                            f"  store read {suggestion} --retry-from {args.store_path}",
                            file=sys.stderr,
                        )
                return 1
            _print_result(store_read_result, args.json)
            return 0
        elif store_action == "list":
            tag_list = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else None
            store_list_result = list_memory_store(
                cwd,
                prefix=args.prefix,
                tags=tag_list,
                max_results=args.max_results,
            )
            _print_result(store_list_result, args.json)
            return 0
        elif store_action == "delete":
            store_delete_result = delete_memory_store(cwd, store_path=args.store_path)
            _print_result(store_delete_result, args.json)
            return 0
        else:
            parser.parse_args(["store", "--help"])
            return 1

    if args.command == "diary":
        return _run_diary_command(args, cwd, parser)

    return 1


def _run_diary_command(args: argparse.Namespace, cwd: str, parser: argparse.ArgumentParser) -> int:
    action = getattr(args, "diary_action", None)
    if action == "status":
        _print_result(diary_status(cwd), args.json)
        return 0
    if action == "checkpoint":
        _print_result(write_manual_checkpoint(cwd), args.json)
        return 0
    if action == "pack":
        result = build_pack(
            from_date=getattr(args, "pack_from", None),
            to_date=getattr(args, "pack_to", None),
            out=getattr(args, "pack_out", None),
        )
        _print_result(result, args.json)
        return 0
    if action == "analyze":
        analysis_result = analyze_diary(
            pack=getattr(args, "analyze_pack", None),
            diary=getattr(args, "analyze_diary", None),
            project=getattr(args, "analyze_project", None),
        )
        _print_result(analysis_result, args.json)
        return 0 if analysis_result.get("ok") else 1
    if action == "prune-ephemeral":
        prune_result = prune_ephemeral(apply=args.apply, project_ids=args.project or ())
        _print_result(prune_result, args.json)
        return 0 if prune_result["ok"] else 1
    if action == "approve":
        if not _diary_confirmed(args, APPROVE_NOTICE, prompt="Approve the field diary? [y/N]: "):
            _print_result(
                diary_approve(getattr(args, "level", "counts"), confirmed=False),
                args.json,
            )
            return 1
        _print_result(diary_approve(args.level, confirmed=True), args.json)
        return 0
    if action == "revoke":
        _print_result(diary_revoke(), args.json)
        return 0
    if action == "mute":
        _print_result(diary_mute(cwd), args.json)
        return 0
    if action == "unmute":
        _print_result(diary_unmute(cwd), args.json)
        return 0
    if action == "wipe":
        wipe_notice = (
            "This deletes the local field diary and any field packs on this machine.\n"
            "Nothing is sent. Memory-store files are not touched.\n"
        )
        if not _diary_confirmed(args, wipe_notice, prompt="Wipe the field diary? [y/N]: "):
            _print_result(diary_wipe(confirmed=False), args.json)
            return 1
        _print_result(diary_wipe(confirmed=True), args.json)
        return 0
    parser.parse_args(["diary", "--help"])
    return 1


def _diary_confirmed(args: argparse.Namespace, notice: str, *, prompt: str) -> bool:
    """TTY yes or --yes. --json without --yes is a refuse (agents cannot consent)."""
    if getattr(args, "yes", False):
        if not args.json:
            print(notice.rstrip())
        return True
    if args.json or not sys.stdin.isatty():
        return False
    print(notice.rstrip())
    try:
        choice = input(prompt).strip().lower()
    except EOFError:
        return False
    return choice in {"y", "yes"}
