"""User-wide Tier 0 directives."""

from memory_fabric.contracts import MemorySection
from memory_fabric.locking import locked_file
from memory_fabric.paths import global_memory_dir

_SCAFFOLD = """# Global Directives

Keep developer-wide coding preferences and verification expectations here.
Add project-specific conventions to that project's framework rules.
"""


def initialize_global_memory() -> dict[str, bool | str]:
    path = global_memory_dir() / "directives.md"
    with locked_file(path):
        try:
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(_SCAFFOLD)
        except FileExistsError:
            if not path.is_file():
                raise
            return {"created": False, "path": str(path)}
    return {"created": True, "path": str(path)}


def read_global_memory() -> MemorySection:
    path = global_memory_dir() / "directives.md"
    warnings: list[str] = []
    try:
        body = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        body = ""
        warnings.append("Tier 0 directives are missing. Run ai-memory global init to create them.")
    except (OSError, UnicodeError) as exc:
        body = ""
        warnings.append(f"Could not read Tier 0 directives: {exc}")
    return {
        "section": "global/directives",
        "path": str(path),
        "text": body,
        "metadata": {},
        "truncated": False,
        "warnings": warnings,
    }
