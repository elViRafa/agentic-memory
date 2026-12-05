"""Deterministic, local human views over the Markdown memory store."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import local_memory_dir
from memory_fabric.storage._evidence import evidence_state
from memory_fabric.storage._shared import _is_searchable_memory_path, _iter_markdown_files
from memory_fabric.storage.hygiene import is_posture_path

_CATEGORIES = ("episodic", "decisions", "failures")
_RELATIVE_DATE = re.compile(r"([1-9]\d*)d\Z")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
_MARKDOWN_SPECIAL = re.compile(r"([\\\x60*_[\]{}()!#~|])")


@dataclass(frozen=True)
class _Entry:
    key: str
    metadata: dict[str, Any]
    body: str

    @property
    def category(self) -> str:
        return self.key.partition("/")[0]

    @property
    def title(self) -> str:
        title = str(self.metadata.get("title") or "").strip()
        if title:
            return title
        first_line = self.body.lstrip().split("\n", 1)[0]
        return first_line.removeprefix("# ").strip() if first_line.startswith("# ") else self.key

    @property
    def summary(self) -> str:
        summary = str(self.metadata.get("summary") or "").strip()
        if summary:
            return summary
        return next(
            (
                line.strip()
                for line in self.body.splitlines()
                if line.strip() and not line.lstrip().startswith("#")
            ),
            "",
        )

    @property
    def successor(self) -> str:
        return str(self.metadata.get("superseded_by") or "").strip()

    @property
    def occurrences(self) -> int:
        try:
            return max(1, int(self.metadata.get("occurrences") or 1))
        except (ValueError, TypeError, OverflowError):
            return 1

    def recorded_on(self) -> date | None:
        return (
            _episodic_date(self.key)
            or _parse_date(self.metadata.get("last_updated"))
            or _parse_date(self.metadata.get("valid_from"))
        )


def _parse_date(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _episodic_date(key: str) -> date | None:
    return _parse_date(key.rsplit("/", 1)[-1]) if key.startswith("episodic/") else None


def _cutoff(since: str, today: date) -> date:
    try:
        if match := _RELATIVE_DATE.fullmatch(since):
            return today - timedelta(days=int(match[1]) - 1)
        if _ISO_DATE.fullmatch(since):
            return date.fromisoformat(since)
    except (ValueError, OverflowError):
        pass
    raise ValueError("--since must be a positive day count such as 7d or a date YYYY-MM-DD.")


def _read_entry(path: Path, key: str) -> _Entry | None:
    try:
        metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, FrontmatterError):
        return None
    return _Entry(key, metadata, body)


def _entries(
    memory: Path, categories: tuple[str, ...] = (), *, cutoff: date | None = None
) -> Iterator[_Entry]:
    store = memory / "memory-store"
    roots = [store / category for category in categories] if categories else [store]
    for root in roots:
        for path in _iter_markdown_files(root):
            if path.is_symlink() or not _is_searchable_memory_path(memory, path):
                continue
            key = path.relative_to(store).with_suffix("").as_posix()
            if cutoff is not None and (recorded := _episodic_date(key)) and recorded < cutoff:
                continue
            entry = _read_entry(path, key)
            if entry is not None and not entry.metadata.get("generated"):
                yield entry


def _inline(text: str, limit: int = 260) -> str:
    line = " ".join(text.split())
    if len(line) > limit:
        line = line[: limit - 1].rstrip() + "…"
    return _MARKDOWN_SPECIAL.sub(r"\\\1", escape(line, quote=False))


def digest_memory(cwd: str, since: str = "7d", *, today: date | None = None) -> str:
    """Summarize matching entries in reverse calendar order."""
    cutoff = _cutoff(since, today or date.today())
    timeline = [
        (recorded, entry)
        for entry in _entries(local_memory_dir(cwd), _CATEGORIES, cutoff=cutoff)
        if (recorded := entry.recorded_on()) is not None and recorded >= cutoff
    ]
    timeline.sort(key=lambda row: (-row[0].toordinal(), row[1].key))
    lines = ["# Memory digest", "", f"Since {cutoff.isoformat()} (inclusive)."]
    previous = None
    for recorded, entry in timeline:
        if recorded != previous:
            lines.extend(("", f"## {recorded.isoformat()}", ""))
            previous = recorded
        summary = _inline(entry.summary)
        count = f", {entry.occurrences} occurrences" if entry.category == "failures" else ""
        suffix = f" — {summary}" if summary else ""
        lines.append(f"- **{_inline(entry.title, 160)}** ({_inline(entry.key)}{count}){suffix}")
    if not timeline:
        lines.extend(("", "No matching memories."))
    return "\n".join(lines) + "\n"


def write_view_output(path: Path, text: str) -> Path:
    """Replace a complete report atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            dir=path.parent, encoding="utf-8", newline="\n", mode="w", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return path


def _details(entry: _Entry) -> str:
    return (
        f"<details><summary>{escape(entry.title)}</summary>"
        f"<pre>{escape(entry.body.strip())}</pre></details>"
    )


def _postures(entries: list[_Entry]) -> str:
    return "\n".join(
        _details(entry)
        for entry in entries
        if is_posture_path(entry.key, role=str(entry.metadata.get("role") or ""))
        and not entry.metadata.get("closed_at")
        and evidence_state(
            f"store/{entry.key}",
            str(entry.metadata.get("review_status") or ""),
            entry.successor,
            "posture",
        )
        == "current"
    )


def _maps(memory: Path) -> str:
    maps = []
    for path in sorted(memory.glob("*.md")):
        if path.is_symlink() or path.stem in {"index", "reviews", "consolidated_memory"}:
            continue
        entry = _read_entry(path, path.stem)
        if entry is not None and entry.metadata.get("generated_from"):
            maps.append(_details(entry))
    return "\n".join(maps)


def _closures(entries: list[_Entry]) -> str:
    # Link each explicit edge once. Cycles are navigable without recursive expansion.
    known = {entry.key: entry for entry in entries}
    edges = [(entry.key, entry.successor) for entry in entries if entry.successor]
    if not edges:
        return ""
    nodes = sorted({key for edge in edges for key in edge if key in known})
    anchors = {key: f"closure-{i}" for i, key in enumerate(nodes)}
    links = []
    for key, successor in edges:
        if successor in anchors:
            target = f'<a href="#{anchors[successor]}">{escape(successor)}</a>'
        else:
            target = f"{escape(successor)} (missing)"
        kind = str(known[key].metadata.get("close_kind") or "").strip()
        links.append(f"<li>{escape(key)} → {target} {escape(kind)}</li>")
    records = [
        f'<article id="{anchors[key]}"><h3>{escape(key)}</h3>{_details(known[key])}</article>'
        for key in nodes
    ]
    return "<ul>" + "".join(links) + "</ul>" + "".join(records)


def _failures(entries: list[_Entry]) -> str:
    failures = sorted(
        (entry for entry in entries if entry.category == "failures"),
        key=lambda entry: (-entry.occurrences, entry.key),
    )
    if not failures:
        return ""
    rows = "".join(
        f"<tr><td>{escape(entry.title)}</td><td>{entry.occurrences}</td></tr>" for entry in failures
    )
    return (
        "<table><thead><tr><th>Failure</th><th>Occurrences</th></tr></thead><tbody>"
        + rows
        + "</tbody></table>"
    )


def render_viewer(cwd: str) -> str:
    """Render saved memory as escaped text with local navigation."""
    memory = local_memory_dir(cwd)
    entries = list(_entries(memory))
    sections = (
        ("posture", "Active posture", _postures(entries)),
        ("maps", "Category maps", _maps(memory)),
        ("closures", "Closure chains", _closures(entries)),
        ("failures", "Failure counts", _failures(entries)),
    )
    nav = " · ".join(f'<a href="#{anchor}">{title}</a>' for anchor, title, _ in sections)
    contents = "\n".join(
        f'<section id="{anchor}"><h2>{title}</h2>{body or "<p>No entries.</p>"}</section>'
        for anchor, title, body in sections
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Memory Fabric</title>
<style>
:root {{color-scheme: light dark; font: 1rem/1.5 system-ui, sans-serif}}
body {{max-width: 58rem; padding: 1.5rem; margin: auto}}
nav {{margin-bottom: 2rem}}
section {{margin-block: 2rem}}
details, td, th {{padding: .5rem}}
pre {{white-space: pre-wrap; overflow-wrap: anywhere}}
table {{border-collapse: collapse; text-align: left}}
th, td {{border-bottom: 1px solid GrayText}}
</style></head>
<body><header><h1>Memory Fabric</h1><nav aria-label="Memory views">{nav}</nav></header>
<main>{contents}</main></body></html>
"""


def write_viewer(cwd: str) -> Path:
    memory = local_memory_dir(cwd)
    if not memory.is_dir():
        raise ValueError("Run ai-memory init before generating the viewer.")
    output = memory / "private" / "viewer.html"
    if output.parent.resolve() != output.parent:
        raise ValueError("The viewer output directory must be inside the workspace.")
    return write_view_output(output, render_viewer(cwd))
