"""Cursor's stdio protocol and lifecycle dispatch."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

from memory_fabric.llm import load_env_from_cwd
from memory_fabric.storage.capture import guard_journal, mark_session_start
from memory_fabric.storage.dream import dream
from memory_fabric.storage.hook_guard import run_hook_guard
from memory_fabric.storage.lifecycle import store_index_is_stale


def session_start_context(cwd: str) -> str:
    from memory_fabric.storage.review import count_pending_proposals

    message = (
        f'Memory Fabric reminder for "{cwd}": On Turn 1, pass the known task '
        "as query to read_combined_context_tool. When relevant files are known, "
        "use context_for_task_tool with the task query and comma-separated files_open. "
        "If the task is unknown and steering and maps have not been loaded, call "
        "read_combined_context_tool with the project root. Before your final response, "
        "call write_session_journal_tool to log what was accomplished."
    )
    if pending := count_pending_proposals(cwd):
        message += (
            f" {pending} review proposal(s) pending. Use list_pending_reviews_tool to inspect them."
        )
    return message


def _warn(action: str, exc: Exception) -> None:
    print(f"Memory Fabric {action} hook skipped: {exc}", file=sys.stderr)


def run_cursor_hook(cwd: str, action: str) -> int:
    try:
        load_env_from_cwd(cwd)
    except Exception as exc:  # noqa: BLE001 - still run the hook with the ambient environment.
        _warn(action, exc)
    payload: dict[str, Any] = {}
    try:
        if action == "cursor-start":
            mark_session_start(cwd, client="cursor")
            payload["additional_context"] = session_start_context(cwd)
        elif action == "cursor-guard":
            code, message = run_hook_guard(cwd)
            print(message)
            return code
        else:
            try:
                if action == "cursor-precompact" or store_index_is_stale(cwd):
                    asyncio.run(
                        dream(
                            cwd, mode="light", apply=True, ignore_cooldown=action == "cursor-stop"
                        )
                    )
            except Exception as exc:  # noqa: BLE001 - a Dream error cannot block journaling.
                _warn(action, exc)
            if action == "cursor-stop":
                guard = guard_journal(cwd)
                if not guard["ok"]:
                    print(guard["reason"], file=sys.stderr)
                    return 2
    except Exception as exc:  # noqa: BLE001 - an unexpected hook error must fail open.
        _warn(action, exc)
        if action == "cursor-guard":
            payload["permission"] = "allow"
    print(json.dumps(payload))
    return 0
