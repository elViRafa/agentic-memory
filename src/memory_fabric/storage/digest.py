"""Offline HTML viewer and digest entry points for the local memory store."""

from __future__ import annotations

from collections.abc import Iterator
from html import escape
from pathlib import Path

from memory_fabric._digest import _Entry, _read_entries, _read_entry
from memory_fabric._digest import digest_memory as digest_memory
from memory_fabric._digest import write_view_output as write_view_output
from memory_fabric.paths import local_memory_dir
from memory_fabric.storage._evidence import evidence_state
from memory_fabric.storage._shared import (
    _has_broken_evidence,
    _is_direct_memory_path,
    _is_searchable_memory_path,
    _iter_markdown_files,
    _retrieval_status,
)
from memory_fabric.storage.hygiene import is_posture_path


def _entries(memory: Path) -> Iterator[_Entry]:
    store = memory / "memory-store"
    paths = (
        (path, path.relative_to(store).with_suffix("").as_posix())
        for path in _iter_markdown_files(store)
        if _is_direct_memory_path(path) and _is_searchable_memory_path(memory, path)
    )
    return _read_entries(paths)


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
            _retrieval_status(entry.metadata),
            entry.successor,
            "posture",
        )
        == "current"
    )


def _maps(memory: Path) -> str:
    maps = []
    for path in sorted(memory.glob("*.md")):
        if not _is_direct_memory_path(path) or path.stem in {
            "index",
            "reviews",
            "consolidated_memory",
        }:
            continue
        entry = _read_entry(path, path.stem)
        if (
            entry is not None
            and entry.metadata.get("generated_from")
            and not _has_broken_evidence(entry.metadata)
        ):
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
