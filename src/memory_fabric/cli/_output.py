"""Command line interface for Memory Fabric."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from memory_fabric.contracts import EvalResult, MigrateResult


def _print_migrate_plan(result: MigrateResult) -> None:
    """Human-readable plan listing for `ai-memory migrate` (non-JSON output)."""
    plan = result.get("plan") or []
    if not plan:
        print("Nothing to migrate: no legacy hand-written sections found.")
        return
    print("Migration plan (dry run):" if result.get("dry_run") else "Migration applied:")
    for section_plan in plan:
        marker = " [LLM-named]" if section_plan.get("llm_named") else ""
        print(f"  {section_plan['section']}.md -> memory-store/{section_plan['category']}/{marker}")
        for entry in section_plan.get("entries", []):
            print(
                f"    - {entry['store_path']}  ({entry['status']}, {entry['chars']} chars)"
                f"  <- {entry['source']}"
            )


def _print_result(result: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    if isinstance(result, list):
        for item in result:
            print(_format_item(item))
        return

    if isinstance(result, dict) and result.get("kind") == "memory" and "coverage" in result:
        from memory_fabric.eval.reports import evaluation_summary

        print(*evaluation_summary(cast("EvalResult", result)), sep="\n")
        for key, value in result.items():
            if key not in {"status", "score", "coverage", "blocking_reasons", "advisories"}:
                print(f"{key}: {_format_value(value)}")
        return

    if isinstance(result, dict):
        for key, value in result.items():
            print(f"{key}: {_format_value(value)}")
        return

    print(result)


def _format_item(item: Any) -> str:
    if isinstance(item, dict):
        if {"path", "line", "snippet"}.issubset(item):
            line = f"{item['path']}:{item['line']}: {item['snippet']}"
            if "store_path" in item:
                line += f"\n  store_path: {item['store_path']}  cwd: {item['cwd']}"
            return line
        return json.dumps(item, ensure_ascii=False)
    return str(item)


def _format_value(value: Any) -> str:
    if isinstance(value, list):
        if not value:
            return "[]"
        return "\n  - " + "\n  - ".join(str(item) for item in value)
    if isinstance(value, dict):
        return "\n" + json.dumps(value, indent=2, ensure_ascii=False)
    return str(value)
