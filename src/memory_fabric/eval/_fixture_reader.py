"""Read and normalize the retrieval fixture file."""

from __future__ import annotations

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


def _parse_simple_retrieval_yaml(text: str, *, strict: bool = False) -> list[dict[str, Any]]:
    """Minimal parser for the retrieval fixture shape. No PyYAML dependency."""
    cases: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    list_key: str | None = None
    for number, raw_line in enumerate(text.splitlines(), start=1):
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
            if strict and stripped != "cases:":
                raise ValueError(f"Expected a retrieval case at line {number}.")
            continue
        if stripped.startswith("query:"):
            current["query"] = stripped.split(":", 1)[1].strip().strip("\"'")
            list_key = None
        elif stripped.startswith("k:"):
            try:
                current["k"] = int(stripped.split(":", 1)[1].strip())
            except ValueError:
                if strict:
                    raise ValueError(f"Invalid retrieval case k at line {number}.") from None
            list_key = None
        elif stripped.startswith("use_pack:"):
            flag = stripped.split(":", 1)[1].strip().lower()
            if strict and flag not in {"1", "0", "true", "false", "yes", "no"}:
                raise ValueError(f"Invalid use_pack flag at line {number}.")
            current["use_pack"] = flag in {"1", "true", "yes"}
            list_key = None
        elif stripped.startswith("must_include_store_path:"):
            current["must_include_store_path"] = stripped.split(":", 1)[1].strip().strip("\"'")
            list_key = None
        elif stripped.startswith("must_exclude_store_path:"):
            current["must_exclude_store_path"] = stripped.split(":", 1)[1].strip().strip("\"'")
            list_key = None
        elif (
            stripped.partition(":")[0]
            in {
                "expected_store_paths",
                "must_include_store_paths",
                "must_exclude_store_paths",
            }
            and ":" in stripped
        ):
            list_key, _, value = stripped.partition(":")
            if strict and value.strip():
                raise ValueError(f"Expected a block list of retrieval paths at line {number}.")
        elif list_key and stripped.startswith("- "):
            current.setdefault(list_key, []).append(stripped[2:].strip().strip("\"'"))
        else:
            if strict:
                raise ValueError(f"Unsupported retrieval fixture syntax at line {number}.")
            list_key = None
    if current:
        cases.append(current)
    return cases
