"""Draft project steering from checked-in repository facts."""

from __future__ import annotations

import json
import re
import tomllib
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.locking import locked_file
from memory_fabric.paths import local_memory_dir, project_root
from memory_fabric.security import redact_secrets
from memory_fabric.storage._shared import _write_markdown_if_changed
from memory_fabric.storage.hygiene import steering_body_is_placeholder
from memory_fabric.storage.lifecycle import sync_agent_rules
from memory_fabric.templates import SECTION_TEMPLATES, build_empty_section, now_iso

_MANIFESTS = ("pyproject.toml", "package.json", "build.gradle.kts", "build.gradle", "Cargo.toml")
_DEFINITION = re.compile(
    r"^\s*(?:[-*]\s+)?\**([^:#\n]{2,48}?)\**\s*(?:[\u2014\u2013]|\s-\s|:\s+)\s*(.{5,175})$"
)
_PYTHON_STACK = {
    "django": "Django",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "sqlalchemy": "SQLAlchemy",
}
_NODE_STACK = {
    "react": "React",
    "vite": "Vite",
    "vue": "Vue",
    "svelte": "Svelte",
    "next": "Next.js",
}


def _read(path: Path, root: Path, warnings: list[str]) -> str:
    if not path.is_file():
        return ""
    try:
        if not path.resolve().is_relative_to(root):
            warnings.append(f"Skipped a source outside the repository: {path.name}")
            return ""
        with path.open(encoding="utf-8-sig") as stream:
            return stream.read(65_536)
    except (OSError, UnicodeError, RuntimeError) as exc:
        warnings.append(f"Could not read {path.relative_to(root).as_posix()}: {exc}")
        return ""


def _manifest_rules(path: Path, raw: str, warnings: list[str]) -> list[str]:
    name = path.name
    label = path.as_posix()
    try:
        if name == "pyproject.toml":
            config = tomllib.loads(raw)
            project = config.get("project", {})
            tool = config.get("tool", {})
            deps = re.findall(r"(?im)[\w-]+", str(project.get("dependencies", [])).lower())
            stack = [display for dep, display in _PYTHON_STACK.items() if dep in deps]
            rules = [f"Use {', '.join(stack)} as declared in {label}."] if stack else []
            if required := project.get("requires-python"):
                rules.append(f"Keep Python compatible with {required} as declared in {label}.")
            if "pytest" in tool or re.search(r"\bpytest\b", raw):
                where = f" from {path.parent.as_posix()}" if path.parent != Path(".") else ""
                rules.append(f"Run pytest{where} for Python tests.")
            return rules or [f"Use the Python project configuration in {label}."]
        if name == "package.json":
            config = json.loads(raw)
            deps = config.get("dependencies", {}) | config.get("devDependencies", {})
            scripts = config.get("scripts", {})
            package_manager = str(config.get("packageManager") or "npm").split("@", 1)[0]
            stack = [display for dep, display in _NODE_STACK.items() if dep in deps]
            parts = [f"Use {', '.join(stack)} as declared in {label}."] if stack else []
            for script in ("test", "lint", "build"):
                if script in scripts:
                    parts.append(
                        f"For {script}, run {package_manager} run {script} from {path.parent.as_posix()}."
                    )
            return parts or [f"Use the Node package configuration in {label}."]
        if name == "Cargo.toml":
            tomllib.loads(raw)
            return [
                f"Use the Rust crate configuration in {label}. Run cargo test from {path.parent.as_posix()}."
            ]
        stack = [
            item
            for item in ("Android", "Kotlin", "Room", "WorkManager")
            if item.lower() in raw.lower()
        ]
        target = ", ".join(stack) if stack else "Gradle"
        return [
            f"Use {target} as configured in {label}. Run tests through the Gradle wrapper when present."
        ]
    except (ValueError, TypeError, AttributeError) as exc:
        warnings.append(f"Could not parse {label}: {exc}")
        return []


def _readme_facts(readme: str) -> tuple[list[str], list[str]]:
    terms: dict[str, str] = {}
    rules: list[str] = []
    in_code = False
    for line in readme.splitlines():
        if line.strip().startswith(("\x60\x60\x60", "~~~")):
            in_code = not in_code
            continue
        if in_code:
            continue
        if re.search(r"\bsqlite\b", line, re.IGNORECASE):
            rules.append("Use SQLite for persistence as documented in the README.")
        if re.search(r"\bpix_rules\.yaml\b", line) and len(line) <= 170:
            rules.append(line.strip().lstrip("-* ").strip())
        if match := _DEFINITION.match(line):
            term, definition = (part.strip(" *\x60") for part in match.groups())
            if term and not term.startswith(("[", "<", "!")) and "|" not in term:
                terms.setdefault(term.casefold(), f"{term} — {definition}")
    return list(dict.fromkeys(rules)), list(terms.values())[:12]


def _drafts(root: Path, warnings: list[str]) -> dict[str, str]:
    children = sorted(
        (
            child
            for child in root.iterdir()
            if child.is_dir()
            and not child.name.startswith(".")
            and child.name not in {"node_modules", "target", "build", "dist", "vendor", "venv"}
            and child.resolve().is_relative_to(root)
        ),
        key=lambda child: child.name,
    )
    rules: list[str] = []
    for folder in [root, *children]:
        for name in _MANIFESTS:
            path = folder / name
            if source := _read(path, root, warnings):
                rules.extend(_manifest_rules(path.relative_to(root), source, warnings))
    layouts = [
        child.name
        for child in children
        if child.name in {"api", "app", "backend", "frontend", "src", "test", "tests", "web"}
    ]
    if layouts:
        rules.append(f"Follow the existing layout in {', '.join(layouts)}.")
    readme = next(
        (path for name in ("README.md", "README.rst", "README") if (path := root / name).is_file()),
        root / "README.md",
    )
    readme_rules, terms = _readme_facts(_read(readme, root, warnings))
    rules.extend(readme_rules)
    return {
        section: redact_secrets(heading + "\n\n" + "".join(f"- {line}\n" for line in entries))[0]
        for section, heading, entries in (
            ("framework-rules", "# Framework Rules", list(dict.fromkeys(rules))[:16]),
            ("ubiquitous-language", "# Ubiquitous Language", terms),
        )
        if entries
    }


def _stock_body(section: str, body: str) -> bool:
    normalized = " ".join(body.split())
    template = str(SECTION_TEMPLATES[section]["body"])
    heading = template.splitlines()[0]
    return normalized in {"", heading, " ".join(template.split())}


def bootstrap_steering(cwd: str, *, apply: bool = False) -> dict[str, Any]:
    """Preview deterministic steering and write eligible drafts on explicit apply."""
    root = project_root(cwd)
    memory_dir = local_memory_dir(root)
    if apply and not memory_dir.is_dir():
        raise ValueError("Run ai-memory init before applying steering drafts.")
    warnings: list[str] = []
    drafts = _drafts(root, warnings)
    changed: list[str] = []
    preserved: list[str] = []
    for section in ("framework-rules", "ubiquitous-language"):
        draft = drafts.get(section, "")
        if not draft or steering_body_is_placeholder(draft):
            warnings.append(f"Insufficient repository facts for {section}.")
            continue
        path = memory_dir / f"{section}.md"
        with locked_file(path) if apply else nullcontext():
            try:
                if path.is_symlink():
                    preserved.append(section)
                    continue
                raw = path.read_text(encoding="utf-8") if path.exists() else ""
                if raw.strip():
                    metadata, body = parse_frontmatter(raw)
                    if not _stock_body(section, body):
                        preserved.append(section)
                        continue
                else:
                    metadata, _ = parse_frontmatter(build_empty_section(section))
                if apply:
                    first_fact = draft.splitlines()[2].removeprefix("- ")
                    metadata.update(
                        section=section, role="steering", summary=first_fact, last_updated=now_iso()
                    )
                    if _write_markdown_if_changed(path, metadata, draft):
                        changed.append(section)
            except (FrontmatterError, OSError, UnicodeError) as exc:
                preserved.append(section)
                warnings.append(f"Preserved {section}: {exc}")
    synced = sync_agent_rules(cwd) if apply else None
    return {
        "apply": apply,
        "drafts": drafts,
        "changed": changed,
        "preserved": preserved,
        "sync": synced,
        "warnings": warnings,
    }
