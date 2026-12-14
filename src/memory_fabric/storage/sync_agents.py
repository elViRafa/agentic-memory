"""Compile project steering and manage the agent instruction blocks."""

from __future__ import annotations

import hashlib
import re
import tomllib
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from memory_fabric.locking import locked_file
from memory_fabric.paths import local_memory_dir, project_root
from memory_fabric.storage._shared import (
    _is_ignored_local_memory_path,
    _is_steering_file,
    _read_memory_path,
    _steering_sync_enabled,
    estimate_tokens,
)
from memory_fabric.storage.agent_delivery import CLIENTS, policy, safe_path
from memory_fabric.storage.agent_transaction import apply_changes, read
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
    build_hybrid_instructions,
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


def _outside(text: str) -> str:
    for start, end in (
        (INSTRUCTIONS_BLOCK_START, INSTRUCTIONS_BLOCK_END),
        (DIRECTIVES_BLOCK_START, DIRECTIVES_BLOCK_END),
    ):
        text = re.sub(re.escape(start) + ".*?" + re.escape(end), "", text, flags=re.S)
    return text.strip()


def _imports(text: str) -> list[str]:
    return re.findall(r"(?m)^[ \t]*@(?:\./)?([^\s]+\.md)[ \t]*\r?$", text)


def _validate_imports(
    root: Path, files: dict[Path, str | None], source: Path, stack: tuple[Path, ...] = ()
) -> None:
    if source in stack:
        raise ValueError(f"Circular instruction import at {source}")
    if len(stack) > 12:
        raise ValueError(f"Instruction import chain too deep at {source}")
    if source not in files:
        if not source.is_file():
            raise ValueError(f"Missing instruction import: {source}")
        files[source] = source.read_text(encoding="utf-8")
    content = files[source]
    if content is None:
        raise ValueError(f"Missing instruction import: {source}")
    for name in _imports(content):
        path = source.parent / name
        if (
            ".." in path.parts
            or not path.is_relative_to(root)
            or path.is_relative_to(local_memory_dir(root))
        ):
            raise ValueError(f"Review external or protected import in {source}: {name}")
        _validate_imports(root, files, safe_path(root, path), (*stack, source))


def sync_agent_rules(
    cwd: str,
    check: bool = False,
    *,
    clean_legacy: bool = False,
    layout: str | None = None,
    delivery: dict[str, str] | None = None,
    accept_shared_content: bool = False,
    fresh: bool = False,
    stage: bool = False,
) -> dict[str, Any]:
    """Render all outputs before writing. Configuration is always committed last."""
    root = project_root(cwd)
    memory = local_memory_dir(root)
    warnings: list[str] = []
    key = "would_change" if check else "synced_files"
    result: dict[str, Any] = {
        "success": False,
        key: [],
        "warnings": warnings,
        "directives_synced": [],
        "message": "Agent files need attention.",
    }
    try:
        safe_path(root, memory / "config.toml.lock")
        with nullcontext() if check else locked_file(memory / "config.toml"):
            before, selected, methods, raw, updated = policy(root, layout, delivery, fresh)
            if fresh and (root / "AGENTS.md").exists():
                existing = safe_path(root, root / "AGENTS.md").read_text(encoding="utf-8")
                if _outside(existing) and not delivery:
                    before, selected, methods, raw, updated = policy(
                        root, layout, {"gemini": "standalone"}, fresh
                    )
            result.update(layout=selected, delivery=methods)
            sections = _collect_sync_directives(memory)
            result["directives_synced"] = [name for name, _ in sections]
            directives = build_project_directives_block(sections) if sections else None
            original: dict[Path, bytes | None] = {}
            expected: dict[Path, str | None] = {}
            conflicts: list[str] = []
            # The previous managed root is an independent witness for stale generated
            # directives when steering edits and a layout switch happen together.
            root_path = safe_path(root, root / "AGENTS.md")
            original[root_path] = read(root_path)
            previous_root = (original[root_path] or b"").decode().replace("\r\n", "\n")
            _, marker, body = previous_root.partition(DIRECTIVES_BLOCK_START)
            previous_block = (
                body.partition(DIRECTIVES_BLOCK_END)[0].strip() + "\n" if marker else None
            )

            def current(path: Path) -> str:
                if path not in original:
                    original[path] = read(safe_path(root, path))
                return (original[path] or b"").decode()

            def standalone(
                rel: str, content: str | None, *, retiring: bool = False, known: str | None = None
            ) -> None:
                path = root / rel
                previous = current(path).replace("\r\n", "\n")
                if (
                    original[path] is not None
                    and previous != content
                    and (
                        retiring
                        or content is None
                        or known is not None
                        or (
                            (fresh or layout or delivery)
                            and rel.endswith((".mdc", "memory-fabric.md"))
                        )
                    )
                    and previous != known
                ):
                    conflicts.append(f"Customized rule at {rel}. Review it before synchronizing.")
                if previous == content and original[path] is not None:
                    expected[path] = current(path)
                else:
                    expected[path] = content

            standalone(".agents/rules/memory-store.md", build_agents_rule_memory())
            standalone(".agents/rules/dreaming.md", build_agents_rule_dreaming())
            standalone(".agents/skills/INDEX.md", build_skills_index(_collect_skill_entries(root)))
            standalone(".agents/skills/agent-router/SKILL.md", build_agent_router_skill())
            standalone(
                ".agents/rules/project-directives.md",
                build_agents_rule_directives(directives) if directives else None,
                known=build_agents_rule_directives(previous_block) if previous_block else None,
            )
            custom = _outside(previous_root) not in ("", "---")
            review = []
            imports = []
            for name, client in CLIENTS.items():
                method = methods.get(name)
                path = root / client.path
                old = current(path)
                if client.directives:
                    active = method == "standalone"
                    rule = build_cursor_rule() if name == "cursor" else build_windsurf_rule()
                    builder = (
                        build_cursor_directives if name == "cursor" else build_windsurf_directives
                    )
                    block = builder(directives) if directives else None
                    standalone(
                        client.path, rule if active else None, retiring=not active, known=rule
                    )
                    standalone(
                        client.directives,
                        block if active else None,
                        retiring=not active,
                        known=builder(previous_block)
                        if previous_block
                        else (None if active else block),
                    )
                    if not active and custom and (before != selected or original[path] is not None):
                        review.append(name)
                    continue
                if not method and INSTRUCTIONS_BLOCK_START not in old:
                    continue
                if _has_invalid_managed_markers(old):
                    conflicts.append(
                        f"{path}: invalid Memory Fabric marker pairs; repair them and re-run sync."
                    )
                    continue
                outside = _outside(old)
                inner: str | None = build_combined_instructions()
                block = directives
                if name == "codex":
                    inner = (
                        build_hybrid_instructions()
                        if selected == "hybrid"
                        else build_agents_md_instructions()
                    )
                elif method == "import":
                    imports.append(path)
                    inner, block = "@AGENTS.md", None
                    if "AGENTS.md" in _imports(outside):
                        conflicts.append(
                            f"Existing handwritten AGENTS.md import in {client.path}. Review before switching."
                        )
                    if custom and "AGENTS.md" not in _imports(old):
                        review.append(name)
                elif not method:
                    inner, block = None, None
                elif "AGENTS.md" in _imports(outside):
                    conflicts.append(
                        f"Duplicate AGENTS.md import in {client.path}. Review handwritten rules."
                    )
                text = (
                    _clean_legacy_protocol(old, build_agents_md_instructions())
                    if clean_legacy
                    else old
                )
                text = _splice_marker_block(
                    text,
                    INSTRUCTIONS_BLOCK_START,
                    INSTRUCTIONS_BLOCK_END,
                    inner,
                    separator_rule=name == "codex",
                )
                text = _splice_marker_block(
                    text,
                    DIRECTIVES_BLOCK_START,
                    DIRECTIVES_BLOCK_END,
                    block,
                    insert_before=INSTRUCTIONS_BLOCK_START,
                )
                expected[path] = text if method or text.strip() else None

            if review and not accept_shared_content:
                conflicts.append(
                    "Review handwritten AGENTS.md content for "
                    + ", ".join(review)
                    + " and rerun with --accept-shared-content."
                )
            if not conflicts:
                files = expected.copy()
                for path in imports:
                    _validate_imports(root, files, path)
            result["targets"] = [
                p.relative_to(root).as_posix() for p, v in expected.items() if v is not None
            ]
            if updated != raw:
                config = memory / "config.toml"
                if current(config) != raw:
                    raise ValueError("Configuration changed during synchronization.")
                expected[config] = updated
            changes = {p: v.encode() if v is not None else None for p, v in expected.items()}
            changes = {p: v for p, v in changes.items() if original[p] != v}
            result["changes"] = {
                p.relative_to(root).as_posix(): "delete"
                if v is None
                else "create"
                if original[p] is None
                else "update"
                for p, v in changes.items()
            }
            if check:
                result[key] = list(map(str, changes))
            if conflicts:
                warnings.extend(conflicts)
                return result
            if check:
                result["success"] = not changes
                if not changes:
                    result["message"] = "Agent files are in sync."
                return result
            archive = apply_changes(
                root,
                original,
                changes,
                backup=bool(changes and not fresh and (layout or delivery or review)),
                stage=stage,
                warnings=warnings,
            )
            if archive:
                result["backup"] = archive
            result[key] = list(map(str, changes))
            result.update(success=not warnings, message=f"Synchronized {len(changes)} file(s).")
    except (ValueError, OSError, RuntimeError) as exc:
        warnings.append(str(exc))
    return result


def delivery_health(cwd: str, errors: list[str], warnings: list[str]) -> dict[str, Any]:
    """Inspect actual delivery, including drift that an import would conceal."""
    root = project_root(cwd)
    plan = sync_agent_rules(cwd, check=True)
    methods = plan.get("delivery", {})
    targets = plan.get("targets", [])
    sizes: dict[str, int] = {}
    tokens: dict[str, int] = {}
    health = {
        "layout": plan.get("layout"),
        "delivery": methods,
        "targets": targets,
        "effective_bytes": sizes,
        "estimated_tokens": tokens,
    }
    errors.extend(plan["warnings"])
    for rel, change in plan.get("changes", {}).items():
        if change == "delete":
            warnings.append(f"Unexpected legacy agent file: {rel}")
        elif rel.startswith(".agents/skills/"):
            warnings.append(f"Generated skill needs synchronization: {rel}")
        elif rel in targets:
            errors.append(f"Missing or stale instruction protocol, import or directives: {rel}")
    if plan["warnings"]:
        return health
    limit = 32768
    try:
        config = safe_path(root, root / ".codex/config.toml")
        if config.is_file():
            configured = tomllib.loads(config.read_text(encoding="utf-8")).get(
                "project_doc_max_bytes"
            )
            if type(configured) is int and configured >= 0:
                limit = configured
    except (OSError, ValueError, RuntimeError):
        warnings.append("Unable to inspect Codex project settings. Using the default 32 KiB limit.")
    for name, method in methods.items():
        client = CLIENTS[name]
        source = root / client.path
        paths = {source}
        if method == "native":
            paths = {root / "AGENTS.md"}
        elif method == "standalone" and client.directives in targets:
            paths.add(root / str(client.directives))
        try:
            if method == "import" and source.exists():
                files: dict[Path, str | None] = {}
                _validate_imports(root, files, source)
                paths.update(files)
            contents = [p.read_bytes() for p in paths if p.is_file()]
            sizes[name] = sum(map(len, contents))
            tokens[name] = sum(estimate_tokens(data.decode()) for data in contents)
            if name == "codex" and sizes[name] >= 0.9 * limit:
                label = "32 KiB" if limit == 32768 else f"{limit} bytes"
                warnings.append(
                    f"AGENTS.md approaches the Codex project instruction limit ({label})."
                )
            if sizes[name] > 32768 and name != "codex":
                warnings.append(f"Large instruction surface for {name}: {sizes[name]} bytes.")
            if (
                method == "standalone"
                and source.exists()
                and source.read_text(encoding="utf-8").count(
                    "## Memory Fabric — Semantic Store Agent Instructions"
                )
                > 1
            ):
                warnings.append(f"Duplicate Memory Fabric instructions in {client.path}")
        except (ValueError, OSError, RuntimeError) as exc:
            errors.append(str(exc))
    return health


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
