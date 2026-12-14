"""Initialize the project memory layout and managed rules."""

from __future__ import annotations

from memory_fabric.contracts import InitResult
from memory_fabric.paths import local_memory_dir, memory_store_dir, project_root
from memory_fabric.storage.hooks import sync_git_hooks
from memory_fabric.storage.sync_agents import sync_agent_rules
from memory_fabric.templates import (
    LOCAL_GITIGNORE,
    SECTION_TEMPLATES,
    STORE_CATEGORY_SCAFFOLD,
    build_memory_file,
)


def initialize_memory_fabric(
    cwd: str,
    install_hooks: bool = False,
    memory_prompt: str | None = None,
) -> InitResult:
    root = project_root(cwd)
    memory_dir = local_memory_dir(root)
    fresh = not memory_dir.exists()
    memory_dir.mkdir(parents=True, exist_ok=True)

    files_created: list[str] = []
    warnings: list[str] = []
    for section in SECTION_TEMPLATES:
        path = memory_dir / f"{section}.md"
        if not path.exists():
            path.write_text(build_memory_file(section), encoding="utf-8")
            files_created.append(str(path))

    gitignore = memory_dir / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(LOCAL_GITIGNORE, encoding="utf-8")
        files_created.append(str(gitignore))

    # Create memory-store directory with .gitkeep
    store_dir = memory_store_dir(root)
    store_dir.mkdir(parents=True, exist_ok=True)
    gitkeep = store_dir / ".gitkeep"
    if not gitkeep.exists():
        gitkeep.write_text("", encoding="utf-8")
        files_created.append(str(gitkeep))

    # Pre-scaffold the canonical store categories (ROADMAP Phase 2.2): visible
    # structure steers an agent's first writes toward the right category. Empty
    # dirs are invisible to map regeneration until a first entry lands, so this
    # changes nothing else.
    for category in STORE_CATEGORY_SCAFFOLD:
        category_keep = store_dir / category / ".gitkeep"
        category_keep.parent.mkdir(parents=True, exist_ok=True)
        if not category_keep.exists():
            category_keep.write_text("", encoding="utf-8")
            files_created.append(str(category_keep))

    if memory_prompt is not None:
        prompt_path = memory_dir / "memory_prompt.txt"
        if memory_prompt.strip():
            prompt_path.write_text(memory_prompt.strip() + "\n", encoding="utf-8")
            files_created.append(str(prompt_path))
        elif prompt_path.exists():
            prompt_path.unlink()

    if install_hooks:
        try:
            hooks, hook_warnings = sync_git_hooks(root)
            files_created.extend(hooks)
            warnings.extend(hook_warnings)
        except (OSError, ValueError) as exc:
            warnings.append(f"Could not install Git hooks: {exc}")

    # Generate index.md and memory-store/index.md through the same code path
    # Dreaming uses, so a fresh scaffold already satisfies doctor's consistency
    # checks (P-03: doctor right after init used to show 7 warnings that only
    # a first dream would clear).
    try:
        from memory_fabric.storage.consolidation import _regenerate_index_root

        # compile_consolidated=False: the compiled context document is a
        # Dreaming artifact; init only needs the indexes doctor checks.
        _regenerate_index_root(memory_dir, mode="light", compile_consolidated=False)
    except Exception as exc:  # noqa: BLE001 - reported via warnings, not swallowed.
        warnings.append(f"Could not generate the initial memory indexes: {exc}")

    sync = sync_agent_rules(cwd, fresh=fresh)
    files_created.extend(sync["synced_files"])
    warnings.extend(sync["warnings"])
    return {
        "created": bool(files_created),
        "memory_dir": str(memory_dir),
        "files_created": files_created,
        "warnings": warnings,
    }
