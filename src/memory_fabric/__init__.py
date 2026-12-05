"""Memory Fabric public package API."""

from importlib import import_module
from typing import TYPE_CHECKING, Any

from memory_fabric.version import __version__

if TYPE_CHECKING:
    from memory_fabric.eval import (
        evaluate_dream_quality,
        evaluate_memory_fabric,
        evaluate_memory_quality,
    )
    from memory_fabric.storage import (
        apply_dream_results,
        initialize_memory_fabric,
        keyword_search,
        prepare_dream_payload,
        propose_memory_patch,
        read_combined_context,
        read_section,
        rollback,
        status,
        write_local_memory,
    )
    from memory_fabric.storage.doctor import doctor as doctor
    from memory_fabric.storage.dream import dream as dream

__all__ = [
    "__version__",
    "apply_dream_results",
    "doctor",
    "dream",
    "evaluate_dream_quality",
    "evaluate_memory_fabric",
    "evaluate_memory_quality",
    "initialize_memory_fabric",
    "keyword_search",
    "prepare_dream_payload",
    "propose_memory_patch",
    "read_combined_context",
    "read_section",
    "rollback",
    "status",
    "write_local_memory",
]


def __getattr__(name: str) -> Any:
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    source = "eval" if name.startswith("evaluate_") else "storage"
    value = getattr(import_module(f"memory_fabric.{source}"), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
