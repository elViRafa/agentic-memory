"""Compile project steering and manage the agent instruction blocks."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from memory_fabric.paths import local_memory_dir, project_root
from memory_fabric.storage._shared import (
    _is_ignored_local_memory_path,
    _is_steering_file,
    _read_memory_path,
    _steering_sync_enabled,
)
from memory_fabric.templates import (
    DIRECTIVES_BLOCK_END,
    DIRECTIVES_BLOCK_START,
    INSTRUCTIONS_BLOCK_END,
    INSTRUCTIONS_BLOCK_START,
    build_agent_router_skill,
    build_agents_md_instructions,
    build_agents_rule_directives,
    build_agents_rule_dreaming,
    build_agents_rule_memory,
    build_combined_instructions,
    build_cursor_directives,
    build_cursor_rule,
    build_project_directives_block,
    build_skills_index,
    build_windsurf_directives,
    build_windsurf_rule,
    order_directive_sections,
    wrap_managed_block,
)

# Exact legacy AGENTS.md protocol bodies shipped at v1.5.0 and in the Phase 2
# work tree, with and without the generated introduction. A heading alone
# cannot distinguish an old template from a project's own instructions.
_LEGACY_PROTOCOL_HASHES = frozenset(
    {
        "209cc98b8627bfb95ec073d3f03a48dea1ece9fabcbed22355199dad6b8179f7",
        "103b61f5705e507e18d0dc019f9c9bcf7e78306d2f61ac0c54d72221d872ad5a",
        "1dcc7a190b373167e89d2250913043bddcfab3aa82b5c65e8c478021cdecb4f6",
        "4a93c56fdeca33726188b0b88a674d5b459024682f0a9e0110d04684c71091b0",
    }
)
_LEGACY_PROTOCOL_RE = re.compile(
    r"^(?:# Agent Instructions — Memory Fabric\r?\n|"
    r"## Memory Fabric — Semantic Store Agent Instructions\r?\n)"
    r".*?^- (?:\*\*|\x60)session_label(?:\*\*|\x60): [^\r\n]+",
    re.MULTILINE | re.DOTALL,
)
_FABRIC_HEADING_RE = re.compile(
    r"^#{1,6}\s+(?:Memory Fabric — |Agent Instructions — Memory Fabric)", re.MULTILINE
)


def _splice_marker_block(
    text: str,
    start: str,
    end: str,
    inner: str | None,
    insert_before: str | None = None,
    *,
    separator_rule: bool = False,
) -> str:
    """Replace/append/remove a marker-managed block, touching nothing outside it.

    ``inner`` is the block's new content (markers added here); ``None`` removes
    the block entirely. A block that is already present is always replaced where
    it stands — never relocated, so a file a user has arranged by hand keeps its
    layout. A *new* block is inserted immediately above ``insert_before`` (a
    marker string) when that marker is present, and appended otherwise.

    Insertion adds exactly one blank-line separator on whichever side the new
    block was joined, and removal strips that same separator, so
    append/prepend → remove → re-insert round-trips content outside the markers
    byte-for-byte.
    """
    newline = "\r\n" if "\r\n" in text else "\n"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
    match = pattern.search(text)
    if inner is not None:
        block = wrap_managed_block(start, inner, end).replace("\n", newline)
        if match:
            return text[: match.start()] + block + text[match.end() :]
        if not text:
            return block + newline
        anchor = text.find(insert_before) if insert_before else -1
        if anchor != -1:
            return text[:anchor] + block + newline * 2 + text[anchor:]
        separator = newline if text.endswith("\n") else newline * 2
        if separator_rule and text.strip():
            separator += "---" + newline * 2
        return text + separator + block + newline
    if not match:
        return text
    before, after = text[: match.start()], text[match.end() :]
    if after.startswith(newline):
        after = after[len(newline) :]
    if before.endswith(newline * 2):
        before = before[: -len(newline)]
    elif after.startswith(newline):
        after = after[len(newline) :]
    return before + after


def _collect_sync_directives(memory_dir: Path) -> list[tuple[str, str]]:
    """`(section, body)` pairs for every steering section with `sync: true`
    (the default), in deterministic composition order, frontmatter stripped."""
    if not memory_dir.exists():
        return []
    by_name: dict[str, str] = {}
    for path in sorted(memory_dir.glob("*.md")):
        if _is_ignored_local_memory_path(memory_dir, path) or not _is_steering_file(path):
            continue
        if not _steering_sync_enabled(path):
            continue
        section, _metadata, body, read_warning = _read_memory_path(path)
        if read_warning:
            continue
        by_name[section] = body.strip()
    return [(name, by_name[name]) for name in order_directive_sections(list(by_name))]


def _clean_legacy_protocol(text: str, inner: str) -> str:
    """Replace only a complete known unmarked template, anywhere in the file."""
    newline = "\r\n" if "\r\n" in text else "\n"
    managed = INSTRUCTIONS_BLOCK_START in text
    ranges = []
    for start, end in (
        (INSTRUCTIONS_BLOCK_START, INSTRUCTIONS_BLOCK_END),
        (DIRECTIVES_BLOCK_START, DIRECTIVES_BLOCK_END),
    ):
        offset = text.find(start)
        if offset != -1:
            ranges.append((offset, text.index(end, offset) + len(end)))

    candidates = list(_LEGACY_PROTOCOL_RE.finditer(text))
    for match in reversed(candidates):
        if any(start <= match.start() < end for start, end in ranges):
            continue
        body = match[0].replace("\r\n", "\n")
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if digest not in _LEGACY_PROTOCOL_HASHES and body != inner.strip():
            continue
        replacement = (
            ""
            if managed
            else wrap_managed_block(
                INSTRUCTIONS_BLOCK_START, inner, INSTRUCTIONS_BLOCK_END
            ).replace("\n", newline)
        )
        text = text[: match.start()] + replacement + text[match.end() :]
        managed = True
    return text


def _has_invalid_managed_markers(text: str) -> bool:
    pairs = (
        (INSTRUCTIONS_BLOCK_START, INSTRUCTIONS_BLOCK_END),
        (DIRECTIVES_BLOCK_START, DIRECTIVES_BLOCK_END),
    )
    active = None
    seen = set()
    markers = {marker for pair in pairs for marker in pair}
    for line in text.splitlines():
        if line not in markers:
            continue
        if line in seen:
            return True
        seen.add(line)
        if active is not None:
            if line != active:
                return True
            active = None
        else:
            active = next((end for start, end in pairs if line == start), None)
            if active is None:
                return True
    return active is not None or any(
        text.count(start) != int(start in seen) or text.count(end) != int(end in seen)
        for start, end in pairs
    )


def sync_agent_rules(
    cwd: str, check: bool = False, *, clean_legacy: bool = False
) -> dict[str, Any]:
    """Compile agent rules and steering, preserving text outside managed blocks."""
    root = project_root(cwd)
    memory_dir = local_memory_dir(root)
    changed_paths: list[str] = []
    warnings: list[str] = []

    def _write_if_different(path: Path, content: str, *, preserve_newlines: bool = False) -> None:
        newline = "" if preserve_newlines else None
        if path.exists():
            with path.open(encoding="utf-8", newline=newline) as handle:
                if handle.read() == content:
                    return
        changed_paths.append(str(path))
        if check:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline=newline) as handle:
            handle.write(content)

    def _remove_if_present(path: Path) -> None:
        if not path.exists():
            return
        changed_paths.append(str(path))
        if not check:
            path.unlink()

    # Generic IDE rules
    _write_if_different(root / ".agents" / "rules" / "memory-store.md", build_agents_rule_memory())
    _write_if_different(root / ".agents" / "rules" / "dreaming.md", build_agents_rule_dreaming())

    # Cursor
    _write_if_different(root / ".cursor" / "rules" / "memory-fabric.mdc", build_cursor_rule())

    # Skills index + generated router skill (names + one line, not bodies)
    skills_entries = _collect_skill_entries(root)
    _write_if_different(
        root / ".agents" / "skills" / "INDEX.md", build_skills_index(skills_entries)
    )
    _write_if_different(
        root / ".agents" / "skills" / "agent-router" / "SKILL.md", build_agent_router_skill()
    )

    # Windsurf
    _write_if_different(root / ".windsurf" / "rules" / "memory-fabric.md", build_windsurf_rule())

    # Project directives (v1.1): compose every `sync: true` steering section
    # into one document, distributed as full files per tool. With no syncable
    # directive left, the generated files are torn down cleanly.
    directive_sections = _collect_sync_directives(memory_dir)
    directives_synced = [name for name, _body in directive_sections]
    directive_targets = {
        root / ".agents" / "rules" / "project-directives.md": build_agents_rule_directives,
        root / ".cursor" / "rules" / "project-directives.mdc": build_cursor_directives,
        root / ".windsurf" / "rules" / "project-directives.md": build_windsurf_directives,
    }
    directives_block: str | None = None
    if directive_sections:
        directives_block = build_project_directives_block(directive_sections)
        for target, builder in directive_targets.items():
            _write_if_different(target, builder(directives_block))
    else:
        for target in directive_targets:
            _remove_if_present(target)

    shared_files = {
        root / "AGENTS.md": build_agents_md_instructions(),
        root / "CLAUDE.md": build_combined_instructions(),
        root / ".github" / "copilot-instructions.md": build_combined_instructions(),
    }
    invalid = False
    for path, instructions_inner in shared_files.items():
        old_text = path.read_bytes().decode("utf-8") if path.exists() else ""
        if _has_invalid_managed_markers(old_text):
            invalid = True
            warnings.append(
                f"{path}: invalid Memory Fabric marker pairs; repair them and re-run sync."
            )
            continue
        new_text = (
            _clean_legacy_protocol(old_text, instructions_inner) if clean_legacy else old_text
        )
        new_text = _splice_marker_block(
            new_text,
            INSTRUCTIONS_BLOCK_START,
            INSTRUCTIONS_BLOCK_END,
            instructions_inner,
            separator_rule=path.name == "AGENTS.md",
        )
        new_text = _splice_marker_block(
            new_text,
            DIRECTIVES_BLOCK_START,
            DIRECTIVES_BLOCK_END,
            directives_block,
            insert_before=INSTRUCTIONS_BLOCK_START,
        )
        _write_if_different(path, new_text, preserve_newlines=True)

    if check:
        clean = not changed_paths and not invalid
        return {
            "success": clean,
            "message": (
                "Agent files are in sync."
                if clean
                else "Agent files need attention. See would_change and warnings."
            ),
            "would_change": changed_paths,
            "directives_synced": directives_synced,
            "warnings": warnings,
        }
    return {
        "success": not invalid,
        "message": f"Synchronized {len(changed_paths)} file(s).",
        "synced_files": changed_paths,
        "directives_synced": directives_synced,
        "warnings": warnings,
    }


def _skill_oneline(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return path.parent.name
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("description:"):
            return stripped.split(":", 1)[1].strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return path.parent.name


def _collect_skill_entries(root: Path) -> list[tuple[str, str, str]]:
    entries: list[tuple[str, str, str]] = [
        (
            "agent-router",
            "When to use guidelines, memory, code-graph tools, or skills.",
            ".agents/skills/agent-router/SKILL.md",
        )
    ]
    skills_dir = root / ".agents" / "skills"
    if not skills_dir.is_dir():
        return entries
    for skill_md in sorted(skills_dir.rglob("SKILL.md")):
        if skill_md.parent.name == "agent-router":
            continue
        rel = skill_md.relative_to(root).as_posix()
        entries.append((skill_md.parent.name, _skill_oneline(skill_md), rel))
    return entries
