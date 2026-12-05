"""Deterministic Markdown digest over the local memory store."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from fnmatch import fnmatch
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import _IGNORED_LOCAL_MEMORY_DIRS, local_memory_dir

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


def _digest_paths(root: Path, category: str) -> Iterator[tuple[Path, str]]:
    try:
        entries = os.scandir(root)
    except OSError:
        return
    with entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                if entry.name not in _IGNORED_LOCAL_MEMORY_DIRS:
                    yield from _digest_paths(Path(entry.path), f"{category}/{entry.name}")
            elif (
                entry.name != "consolidated_memory.md"
                and fnmatch(entry.name, "*.md")
                and entry.is_file(follow_symlinks=False)
            ):
                yield Path(entry.path), f"{category}/{entry.name[:-3]}"


def _read_entries(
    paths: Iterator[tuple[Path, str]], *, cutoff: date | None = None
) -> Iterator[_Entry]:
    for path, key in paths:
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
    store = local_memory_dir(cwd) / "memory-store"
    paths = (item for category in _CATEGORIES for item in _digest_paths(store / category, category))
    timeline = [
        (recorded, entry)
        for entry in _read_entries(paths, cutoff=cutoff)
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
