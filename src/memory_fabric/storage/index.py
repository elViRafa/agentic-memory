"""Rebuildable SQLite frontmatter index for the memory read path.

Lives at ``.ai-memory/private/index.db`` (gitignored). Ranking runs on the
index; only files that win a budget slot have their bodies re-read.
Missing or corrupt indexes fall back to a full scan — the same degradation
contract used for ``rg`` and LLM providers.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import sqlite3
import stat
import struct
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatch
from functools import lru_cache
from pathlib import Path
from typing import Any

from memory_fabric.paths import local_memory_dir
from memory_fabric.storage._evidence import note_rank_text
from memory_fabric.storage._shared import (
    _IGNORED_LOCAL_MEMORY_DIRS,
    _is_generated_review_map,
    _is_steering_file,
    _is_store_path,
    _path_to_store_path,
    _read_memory_path,
    estimate_tokens,
)
from memory_fabric.storage.ranking import tokenize

SCHEMA_VERSION = 6

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    relpath TEXT PRIMARY KEY,
    section_key TEXT NOT NULL,
    store_path TEXT,
    priority TEXT,
    title TEXT,
    summary TEXT,
    tags TEXT,
    last_updated TEXT,
    review_status TEXT,
    superseded_by TEXT,
    role TEXT,
    body_tokens INTEGER,
    content_hash TEXT,
    mtime REAL,
    is_generated INTEGER,
    is_steering INTEGER,
    is_map INTEGER,
    rank_text TEXT,
    evidence TEXT,
    rank_body_offset INTEGER
);
CREATE TABLE IF NOT EXISTS embeddings (
    path TEXT NOT NULL REFERENCES files(relpath) ON DELETE CASCADE,
    model TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (path, model)
);
"""


@dataclass(frozen=True)
class IndexRow:
    relpath: str
    section_key: str
    store_path: str
    priority: str
    title: str
    summary: str
    tags: list[str]
    last_updated: str
    review_status: str
    superseded_by: str
    body_tokens: int
    content_hash: str
    mtime: float
    is_generated: bool
    is_steering: bool
    is_map: bool
    rank_text: str
    path: Path
    role: str = ""
    evidence: list[str] = field(default_factory=list)


def index_db_path(memory_dir: Path) -> Path:
    return memory_dir / "private" / "index.db"


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _section_key_for(memory_dir: Path, path: Path, section_name: str) -> str:
    if _is_store_path(memory_dir, path):
        store_root = memory_dir / "memory-store"
        try:
            return "store/" + _path_to_store_path(store_root, path)
        except ValueError:
            pass
    return f"local/{section_name}"


def _is_startup_map(memory_dir: Path, path: Path, metadata: dict[str, Any]) -> bool:
    """Root maps + memory-store/index.md — the maps-first startup surface."""
    if path == memory_dir / "memory-store" / "index.md":
        return True
    if path.parent == memory_dir and path.suffix == ".md":
        if path.name == "consolidated_memory.md":
            return False
        return not _is_steering_file(path)
    return bool(metadata.get("generated"))


def _open(db_path: Path) -> sqlite3.Connection | None:
    conn = None
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(_CREATE_SQL)
        if not _migrate_index(conn):
            close_quietly(conn)
            return None
        return conn
    except (OSError, sqlite3.Error):
        close_quietly(conn)
        return None


def _migrate_index(conn: sqlite3.Connection) -> bool:
    version_sql = "SELECT value FROM meta WHERE key = 'schema_version'"
    row = conn.execute(version_sql).fetchone()
    if row is not None and row["value"] == str(SCHEMA_VERSION):
        return True
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(version_sql).fetchone()
        if row is None or row["value"] in {"3", "4", "5"}:
            columns = {column["name"] for column in conn.execute("PRAGMA table_info(files)")}
            if "evidence" not in columns:
                conn.execute("ALTER TABLE files ADD COLUMN evidence TEXT")
            if "rank_body_offset" not in columns:
                conn.execute("ALTER TABLE files ADD COLUMN rank_body_offset INTEGER")
            conn.execute(
                """
                INSERT INTO meta (key, value) VALUES ('schema_version', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (str(SCHEMA_VERSION),),
            )
            return True
        return row["value"] == str(SCHEMA_VERSION)


def _file_mtimes(memory_dir: Path) -> Iterator[tuple[str, float]]:
    """Walk markdown once, reusing directory-entry metadata where available."""
    pending = [(str(memory_dir), "")]
    while pending:
        directory, relative_dir = pending.pop()
        prefix = f"{relative_dir}/" if relative_dir else ""
        is_store_root = os.path.normcase(relative_dir) == "memory-store"
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if entry.name in _IGNORED_LOCAL_MEMORY_DIRS:
                        continue
                    try:
                        if entry.is_symlink() or (
                            os.name == "nt"
                            and entry.stat(follow_symlinks=False).st_reparse_tag
                            == stat.IO_REPARSE_TAG_MOUNT_POINT
                        ):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if not is_store_root or entry.name != "reviews":
                                pending.append((entry.path, prefix + entry.name))
                        elif entry.name != "consolidated_memory.md" and fnmatch(entry.name, "*.md"):
                            file_stat = entry.stat()
                            # Windows DirEntry.stat may omit the link count.
                            if not file_stat.st_nlink:
                                file_stat = os.stat(entry.path, follow_symlinks=False)
                            if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_nlink > 1:
                                continue
                            if (
                                not relative_dir
                                and entry.name == "reviews.md"
                                and _is_generated_review_map(memory_dir, Path(entry.path))
                            ):
                                continue
                            yield prefix + entry.name, file_stat.st_mtime
                    except OSError:
                        continue
        except (FileNotFoundError, NotADirectoryError):
            continue


def sync_index(cwd: str) -> sqlite3.Connection | None:
    """Incrementally update the index. Returns None on any failure."""
    memory_dir = local_memory_dir(cwd)
    if not memory_dir.exists():
        return None
    conn = _open(index_db_path(memory_dir))
    if conn is None:
        return None
    try:
        existing = {
            row["relpath"]: (
                row["mtime"],
                row["content_hash"],
                row["evidence"] is not None and row["rank_body_offset"] is not None,
            )
            for row in conn.execute(
                "SELECT relpath, mtime, content_hash, evidence, rank_body_offset FROM files"
            )
        }
        seen: set[str] = set()
        changed: list[tuple[Path, str, float]] = []
        for relpath, mtime in _file_mtimes(memory_dir):
            seen.add(relpath)
            prev = existing.get(relpath)
            if prev is not None and prev[2] and abs(prev[0] - mtime) < 1e-6:
                continue
            changed.append((memory_dir / relpath, relpath, mtime))
        # Preserve path order on updates while keeping path objects off the warm scan.
        for path, relpath, mtime in sorted(changed):
            prev = existing.get(relpath)
            try:
                raw = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                if prev is not None:
                    conn.execute("DELETE FROM files WHERE relpath = ?", (relpath,))
                continue
            digest = _content_hash(raw)
            if prev is not None and prev[2] and prev[1] == digest:
                conn.execute("UPDATE files SET mtime = ? WHERE relpath = ?", (mtime, relpath))
                continue
            section_name, metadata, body, warning = _read_memory_path(path, text=raw)
            if warning:
                if prev is not None:
                    conn.execute("DELETE FROM files WHERE relpath = ?", (relpath,))
                continue
            title = str(metadata.get("title") or section_name)
            summary = str(metadata.get("summary") or "")
            raw_tags = metadata.get("tags")
            tags: list[str] = [str(t) for t in raw_tags] if isinstance(raw_tags, list) else []
            raw_evidence = metadata.get("evidence")
            evidence = (
                [ref for ref in raw_evidence if isinstance(ref, str)]
                if isinstance(raw_evidence, list)
                else []
            )
            store_path = ""
            if _is_store_path(memory_dir, path):
                try:
                    store_path = _path_to_store_path(memory_dir / "memory-store", path)
                except ValueError:
                    store_path = ""
            rank_text = note_rank_text(path.stem, metadata, body)
            conn.execute(
                """
                INSERT INTO files (
                    relpath, section_key, store_path, priority, title, summary, tags,
                    last_updated, review_status, superseded_by, role, body_tokens, content_hash,
                    mtime, is_generated, is_steering, is_map, rank_text, evidence, rank_body_offset
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(relpath) DO UPDATE SET
                    section_key=excluded.section_key,
                    store_path=excluded.store_path,
                    priority=excluded.priority,
                    title=excluded.title,
                    summary=excluded.summary,
                    tags=excluded.tags,
                    last_updated=excluded.last_updated,
                    review_status=excluded.review_status,
                    superseded_by=excluded.superseded_by,
                    role=excluded.role,
                    body_tokens=excluded.body_tokens,
                    content_hash=excluded.content_hash,
                    mtime=excluded.mtime,
                    is_generated=excluded.is_generated,
                    is_steering=excluded.is_steering,
                    is_map=excluded.is_map,
                    rank_text=excluded.rank_text,
                    evidence=excluded.evidence,
                    rank_body_offset=excluded.rank_body_offset
                """,
                (
                    relpath,
                    _section_key_for(memory_dir, path, section_name),
                    store_path,
                    str(metadata.get("priority") or "medium"),
                    title,
                    summary,
                    json.dumps(tags, ensure_ascii=False),
                    str(metadata.get("last_updated") or ""),
                    str(metadata.get("review_status") or ""),
                    str(metadata.get("superseded_by") or ""),
                    str(metadata.get("role") or ""),
                    estimate_tokens(raw),
                    digest,
                    mtime,
                    1 if metadata.get("generated") else 0,
                    1 if _is_steering_file(path) else 0,
                    1 if _is_startup_map(memory_dir, path, metadata) else 0,
                    rank_text,
                    json.dumps(evidence, ensure_ascii=False),
                    len(rank_text) - len(body),
                ),
            )
        stale = [rel for rel in existing if rel not in seen]
        if stale:
            conn.executemany("DELETE FROM files WHERE relpath = ?", [(rel,) for rel in stale])
        conn.commit()
        return conn
    except (OSError, sqlite3.Error):
        with contextlib.suppress(sqlite3.Error):
            conn.close()
        return None


def load_store_bodies(conn: sqlite3.Connection, memory_dir: Path) -> list[tuple[Path, str]] | None:
    """Recover exact note bodies from the ranking text in a refreshed index."""
    try:
        rows = conn.execute(
            """
            SELECT relpath, rank_text, rank_body_offset FROM files
            WHERE relpath GLOB 'memory-store/*.md' AND relpath NOT GLOB '*/index.md'
            """
        )
        return sorted(
            (memory_dir / row["relpath"], row["rank_text"][row["rank_body_offset"] :])
            for row in rows
        )
    except sqlite3.Error:
        return None


def _strings_from_json(value: str | None) -> list[str]:
    try:
        items = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    return [str(item) for item in items] if isinstance(items, list) else []


def load_rows(conn: sqlite3.Connection, memory_dir: Path) -> list[IndexRow]:
    rows: list[IndexRow] = []
    try:
        for row in conn.execute("SELECT * FROM files"):
            # sqlite3.Row has no .get(); membership is via keys().
            row_keys = row.keys()
            rows.append(
                IndexRow(
                    relpath=row["relpath"],
                    section_key=row["section_key"],
                    store_path=row["store_path"] or "",
                    priority=row["priority"] or "medium",
                    title=row["title"] or "",
                    summary=row["summary"] or "",
                    tags=_strings_from_json(row["tags"]),
                    last_updated=row["last_updated"] or "",
                    review_status=row["review_status"] if "review_status" in row_keys else "",
                    superseded_by=row["superseded_by"] if "superseded_by" in row_keys else "",
                    body_tokens=int(row["body_tokens"] or 0),
                    content_hash=row["content_hash"] or "",
                    mtime=float(row["mtime"] or 0),
                    is_generated=bool(row["is_generated"]),
                    is_steering=bool(row["is_steering"]),
                    is_map=bool(row["is_map"]),
                    rank_text=row["rank_text"] or "",
                    path=memory_dir / row["relpath"],
                    role=row["role"] or "",
                    evidence=_strings_from_json(row["evidence"]),
                )
            )
    except sqlite3.Error:
        return []
    return rows


def load_search_rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Load ranking fields for keyword search without decoding context metadata."""
    try:
        return conn.execute(
            """
            SELECT relpath, section_key, rank_text, priority, last_updated,
                   review_status, superseded_by, role, content_hash
            FROM files WHERE relpath <> 'memory-store/index.md'
            """
        ).fetchall()
    except sqlite3.Error:
        return []


@lru_cache(maxsize=1024)
def _decode_embedding(packed: bytes, dimension: int) -> tuple[tuple[float, ...], float] | None:
    vector = struct.unpack(f"<{dimension}f", packed)
    norm = math.hypot(*vector)
    return (vector, norm) if math.isfinite(norm) else None


def load_embeddings(
    conn: sqlite3.Connection, model: str, hashes: dict[str, str], dimension: int
) -> dict[str, tuple[Sequence[float], float]]:
    """Return validated vectors and their norms for scoring."""
    vectors: dict[str, tuple[Sequence[float], float]] = {}
    for row in conn.execute(
        "SELECT path, content_hash, dim, vector FROM embeddings WHERE model = ?", (model,)
    ):
        path, digest, dim, packed = row
        if hashes.get(path) != digest or not isinstance(dim, int) or dim != dimension:
            continue
        if isinstance(packed, bytes) and len(packed) == 4 * dim:
            decoded = _decode_embedding(packed, dim)
            if decoded is not None:
                vectors[path] = decoded
    return vectors


def save_embeddings(
    conn: sqlite3.Connection,
    model: str,
    vectors: list[tuple[str, str, Sequence[float]]],
) -> None:
    entries = [
        (model, len(vector), struct.pack(f"<{len(vector)}f", *vector), path, digest)
        for path, digest, vector in vectors
    ]
    with conn:
        # Inference runs outside the transaction. A concurrent sync may have
        # updated or deleted a file while its old vector was being calculated.
        conn.executemany(
            """
            INSERT INTO embeddings (path, model, content_hash, dim, vector)
            SELECT relpath, ?, content_hash, ?, ? FROM files
            WHERE relpath = ? AND content_hash = ?
            ON CONFLICT(path, model) DO UPDATE SET
                content_hash=excluded.content_hash, dim=excluded.dim, vector=excluded.vector
            """,
            entries,
        )


def close_quietly(conn: sqlite3.Connection | None) -> None:
    if conn is None:
        return
    with contextlib.suppress(sqlite3.Error):
        conn.close()


def delete_index(cwd: str) -> None:
    """Remove the on-disk index (tests, schema recovery)."""
    path = index_db_path(local_memory_dir(cwd))
    path.unlink(missing_ok=True)


def rank_texts_from_rows(rows: list[IndexRow]) -> list[list[str]]:
    return [tokenize(row.rank_text) for row in rows]
