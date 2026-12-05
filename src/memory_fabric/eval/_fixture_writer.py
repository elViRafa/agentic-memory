"""Write a validated default retrieval fixture through Memory Fabric."""

from __future__ import annotations

from memory_fabric._digest import write_view_output
from memory_fabric.contracts import RetrievalFixtureWriteResult
from memory_fabric.eval._fixture_reader import _parse_simple_retrieval_yaml
from memory_fabric.locking import locked_file
from memory_fabric.paths import local_memory_dir
from memory_fabric.security import redact_secrets
from memory_fabric.storage._shared import _validate_store_path

_PATH_KEYS = (
    "expected_store_paths",
    "must_include_store_paths",
    "must_exclude_store_paths",
    "must_include_store_path",
    "must_exclude_store_path",
)


def write_retrieval_fixture(cwd: str, content: str) -> RetrievalFixtureWriteResult:
    memory = local_memory_dir(cwd)
    if not memory.is_dir():
        raise ValueError("Initialize Memory Fabric before writing a retrieval fixture.")
    if redact_secrets(content)[1]:
        raise ValueError("Retrieval fixture contains secret-like text.")
    cases = _parse_simple_retrieval_yaml(content, strict=True)
    if not cases:
        raise ValueError("Retrieval fixture needs at least one case.")
    for number, case in enumerate(cases, start=1):
        if not case["query"].strip() or not any(case.get(key) for key in _PATH_KEYS):
            raise ValueError(f"Retrieval case {number} needs a query and an expected path.")
        if case["k"] < 1:
            raise ValueError(f"Retrieval case {number} needs a positive k.")
        for key in _PATH_KEYS:
            value = case.get(key, [])
            for path in [value] if isinstance(value, str) else value:
                _validate_store_path(path.strip().strip("/"))

    path = memory / "evals" / "retrieval.yaml"
    if not path.resolve().is_relative_to(memory.parent):
        raise ValueError("The retrieval fixture path leaves the workspace.")
    normalized = content.rstrip() + "\n"
    with locked_file(path):
        try:
            changed = path.read_bytes() != normalized.encode("utf-8")
        except FileNotFoundError:
            changed = True
        if changed:
            write_view_output(path, normalized)
    return {"path": str(path), "case_count": len(cases), "changed": changed}
