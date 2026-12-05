"""Read and normalize the retrieval fixture file."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any


def _load_retrieval_cases(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    if path.suffix == ".json":
        import json

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if isinstance(data, list):
            return [c for c in data if isinstance(c, dict)]
        if isinstance(data, dict) and isinstance(data.get("cases"), list):
            return [c for c in data["cases"] if isinstance(c, dict)]
        return []
    return _parse_simple_retrieval_yaml(raw)


def _parse_simple_retrieval_yaml(text: str) -> list[dict[str, Any]]:
    """Minimal parser for the retrieval fixture shape. No PyYAML dependency."""
    cases: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    list_key: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- query:") or stripped.startswith("-query:"):
            if current:
                cases.append(current)
            current = {
                "query": stripped.split(":", 1)[1].strip().strip("\"'"),
                "expected_store_paths": [],
                "must_include_store_paths": [],
                "must_exclude_store_paths": [],
                "k": 5,
            }
            list_key = None
            continue
        if current is None:
            continue
        if stripped.startswith("query:"):
            current["query"] = stripped.split(":", 1)[1].strip().strip("\"'")
            list_key = None
        elif stripped.startswith("k:"):
            with contextlib.suppress(ValueError):
                current["k"] = int(stripped.split(":", 1)[1].strip())
            list_key = None
        elif stripped.startswith("use_pack:"):
            current["use_pack"] = stripped.split(":", 1)[1].strip().lower() in {
                "1",
                "true",
                "yes",
            }
            list_key = None
        elif stripped.startswith("must_include_store_path:"):
            current["must_include_store_path"] = stripped.split(":", 1)[1].strip().strip("\"'")
            list_key = None
        elif stripped.startswith("must_exclude_store_path:"):
            current["must_exclude_store_path"] = stripped.split(":", 1)[1].strip().strip("\"'")
            list_key = None
        elif stripped.startswith("expected_store_paths:"):
            list_key = "expected_store_paths"
        elif stripped.startswith("must_include_store_paths:"):
            list_key = "must_include_store_paths"
        elif stripped.startswith("must_exclude_store_paths:"):
            list_key = "must_exclude_store_paths"
        elif list_key and stripped.startswith("- "):
            current.setdefault(list_key, []).append(stripped[2:].strip().strip("\"'"))
        else:
            list_key = None
    if current:
        cases.append(current)
    return cases
