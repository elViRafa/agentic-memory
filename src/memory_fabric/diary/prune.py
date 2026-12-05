"""Preview low-volume diary projects and prune explicitly selected IDs."""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile

from memory_fabric.contracts import DiaryPruneResult
from memory_fabric.diary.consent import diary_dir
from memory_fabric.locking import locked_file

_PROJECT_ID = re.compile(r"[0-9a-f]{16}")
_MAX_EPHEMERAL_EVENTS = 2


def _event_project(line: bytes) -> str | None:
    try:
        payload = json.loads(line)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    project = payload.get("project_id") if isinstance(payload, dict) else None
    return project if isinstance(project, str) and _PROJECT_ID.fullmatch(project) else None


def _replace_shard(path: Path, retained: list[bytes]) -> None:
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.writelines(retained)
        shutil.copymode(path, temporary)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def prune_ephemeral(*, apply: bool = False, project_ids: Sequence[str] = ()) -> DiaryPruneResult:
    """Report candidate counts, or remove rows belonging to selected candidates."""
    result: DiaryPruneResult = {"ok": True, "candidates": {}, "removed_events": 0, "warnings": []}
    selected = set(project_ids)
    if (apply and not selected) or any(not _PROJECT_ID.fullmatch(pid) for pid in selected):
        result["ok"] = False
        result["warnings"].append("Supply one or more valid project IDs with --project to apply.")
        return result

    try:
        paths = sorted(path for path in diary_dir().glob("events-*.jsonl") if not path.is_symlink())
        with ExitStack() as locks:
            if apply:
                for path in paths:
                    locks.enter_context(locked_file(path))

            counts: Counter[str] = Counter()
            rows_by_path: dict[Path, list[tuple[str | None, bytes]]] = {}
            for path in paths:
                rows = [
                    (_event_project(line), line)
                    for line in path.read_bytes().splitlines(keepends=True)
                ]
                counts.update(pid for pid, _ in rows if pid is not None)
                if apply:
                    rows_by_path[path] = rows

            result["candidates"] = {
                pid: count
                for pid, count in sorted(counts.items())
                if count <= _MAX_EPHEMERAL_EVENTS and (not selected or pid in selected)
            }
            if not apply:
                return result

            ineligible = sorted(pid for pid in selected if counts[pid] > _MAX_EPHEMERAL_EVENTS)
            if ineligible:
                result["ok"] = False
                result["warnings"].append(
                    "Selected IDs have more than two events: " + ", ".join(ineligible)
                )
                return result

            for path, rows in rows_by_path.items():
                retained = [line for pid, line in rows if pid not in selected]
                removed = len(rows) - len(retained)
                if removed:
                    _replace_shard(path, retained)
                    result["removed_events"] += removed
    except OSError as exc:
        result["ok"] = False
        result["warnings"].append(str(exc))
    return result
