"""Keyword search across local, global, and semantic-store memory files."""

from __future__ import annotations

import heapq
import logging
import math
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import time
import unicodedata
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from memory_fabric.contracts import SearchResult
from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import global_memory_dir, local_memory_dir
from memory_fabric.storage._evidence import (
    EvidenceState,
    evidence_state,
    identifiers,
    note_rank_text,
    query_passage,
    query_tokens,
    topical_match,
)
from memory_fabric.storage._shared import (
    _is_direct_memory_path,
    _is_searchable_memory_path,
    _path_to_store_path,
    _retrieval_status,
    _searchable_paths,
    _store_reference,
    _validate_store_path,
)
from memory_fabric.storage.context import _section_key
from memory_fabric.storage.ranking import blended_score, bm25_scores, tokenize
from memory_fabric.storage.related import RelatedRepo

# Fallback candidate cap when the SQLite index is missing. Index-backed search
# ranks the full local corpus and does not truncate before BM25.
_CANDIDATE_CAP = 200
# A verbatim phrase should outrank a file that only repeats the same words apart.
_PHRASE_BOOST = 4.0


def _owning_root(path: Path, roots: list[Path]) -> Path | None:
    resolved = path.resolve()
    for root in roots:
        try:
            resolved.relative_to(root.resolve())
            return root
        except ValueError:
            continue
    return None


def _path_is_searchable(path: Path, roots: list[Path]) -> bool:
    root = _owning_root(path, roots)
    if root is None:
        return False
    return _is_searchable_memory_path(root, path)


def keyword_search(
    cwd: str,
    query: str,
    max_results: int = 10,
    *,
    semantic: bool = True,
    include_related: bool = False,
    _index: sqlite3.Connection | None = None,
) -> list[SearchResult]:
    """Search memory files by keyword. Returns score-ordered results.

    A sentence is matched on its content words (stopwords removed), not as one
    fixed phrase. Each result includes a ``backend`` field (``index``,
    ``ripgrep``, or ``python``) and a ``score`` from the shared BM25 ranker.
    A file that also contains the original phrase is boosted above a partial
    token match.

    When ``.ai-memory/private/index.db`` is available, ranking uses the full
    local corpus (IDF from every indexed file). Ripgrep/Python scan is only
    the fallback when the index is missing or corrupt.
    """
    if not query.strip() or max_results <= 0:
        return []

    started = time.perf_counter()
    tokens, content = query_tokens(query)
    if not content:
        _record_search(
            cwd,
            [],
            query=query,
            started=started,
            backend="",
            token_n=len(tokens),
            content_token_n=0,
            candidate_n=0,
            phrase_hit=False,
        )
        return []

    from memory_fabric.storage.related import distinct_repos, load_related_repos

    warnings: list[str] = []
    repos = list(distinct_repos(load_related_repos(cwd, warnings))) if include_related else []
    for warning in warnings:
        logging.getLogger(__name__).warning(warning)
    indexed = _keyword_search_index(
        cwd, query, content, max_results, semantic=semantic, repos=repos, index=_index
    )
    if indexed is not None:
        ranked, phrase_hit, candidate_n = indexed
        for result in ranked:
            result.setdefault("backend", "index")
        _record_search(
            cwd,
            ranked,
            query=query,
            started=started,
            backend="index",
            token_n=len(tokens),
            content_token_n=len(content),
            candidate_n=candidate_n,
            phrase_hit=phrase_hit,
        )
        return ranked

    roots = [path for path in [local_memory_dir(cwd), global_memory_dir()] if path.exists()]
    if not roots and not repos:
        _record_search(
            cwd,
            [],
            query=query,
            started=started,
            backend="",
            token_n=len(tokens),
            content_token_n=len(content),
            candidate_n=0,
            phrase_hit=False,
        )
        return []

    candidate_cap = max(_CANDIDATE_CAP, max_results)
    backend = "python"
    raw: list[Path] = []
    scan_capped = False
    if shutil.which("rg"):
        literals = _rg_literals(query, content)
        patterns = [re.escape(term) for term in literals]
        patterns.extend(
            expanded for term in content if (expanded := term.translate(_PT_ACCENTS)) != term
        )
        raw, scan_capped = _keyword_search_rg(patterns, roots, candidate_cap)
        if scan_capped and len(patterns) > len(literals):
            # Expansion must not crowd out the old literal candidate set.
            preferred, _ = _keyword_search_rg(literals, roots, candidate_cap, fixed=True)
            raw = list(dict.fromkeys(preferred + raw))[:candidate_cap]
        if raw:
            backend = "ripgrep"
    enumerated: dict[Path, list[Path]] = {}
    if not raw:
        raw, scan_capped = _keyword_search_python(
            content, roots, candidate_cap, enumerated=enumerated
        )

    notes = _load_candidates(raw)
    if scan_capped:
        _recover_named_candidates(notes, content, roots, enumerated)
    hits, phrase_hit = _rank_notes(query, content, notes)
    related_phrase = _include_related_hits(repos, query, content, hits)
    phrase_hit = phrase_hit or related_phrase
    ranked = _search_results(hits, content, max_results)
    for result in ranked:
        result.setdefault("backend", backend)
    _record_search(
        cwd,
        ranked,
        query=query,
        started=started,
        backend=backend,
        token_n=len(tokens),
        content_token_n=len(content),
        candidate_n=len(set(raw)),
        phrase_hit=phrase_hit,
        scan_capped=scan_capped,
    )
    return ranked


# Only word tokens from query_tokens reach translate. Cover Portuguese NFC
# and its decomposed marks without repeating arbitrary Unicode categories.
_PT_ACCENTS = str.maketrans(
    {
        group[0]: f"[{group}]" + r"[\x{300}-\x{303}\x{308}\x{327}]?"
        for group in ("aáàâã", "eéê", "ií", "oóôõ", "uúü", "cç")
    }
)


def _rg_literals(query: str, content: list[str]) -> list[str]:
    """Keep the folded terms and original surface forms for literal scans."""
    patterns = list(content)
    content_set = set(content)
    for raw in re.findall(r"\w+", query, flags=re.UNICODE):
        folded = tokenize(raw)
        if not folded or folded[0] not in content_set:
            continue
        if raw.casefold() != folded[0]:
            patterns.append(raw)
    return list(dict.fromkeys(patterns))


def _record_search(
    cwd: str,
    ranked: list[SearchResult],
    *,
    query: str,
    started: float,
    backend: str,
    token_n: int,
    content_token_n: int,
    candidate_n: int,
    phrase_hit: bool,
    scan_capped: bool = False,
) -> None:
    from memory_fabric.diary.instrument import record_search_run

    record_search_run(
        cwd,
        ranked,
        query=query,
        ms=(time.perf_counter() - started) * 1000,
        backend=backend,
        token_n=token_n,
        content_token_n=content_token_n,
        candidate_n=candidate_n,
        phrase_hit=phrase_hit,
        scan_capped=scan_capped,
    )


@lru_cache(maxsize=1024)
def _folded_phrase(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch)).casefold()
    return re.sub(r"\s+", " ", stripped).strip()


def _contains_phrase(query: str, text: str) -> bool:
    phrase = _folded_phrase(query)
    if len(phrase) < 2:
        return False
    return phrase in _folded_phrase(text)


@dataclass(frozen=True)
class _SearchNote:
    path: Path
    key: str
    rank_text: str
    priority: str
    updated: str
    review_status: str
    successor: str
    role: str
    body: str | None = None
    first_line: int = 0
    relpath: str = ""
    content_hash: str = ""
    source: str = ""

    @property
    def state(self) -> EvidenceState:
        return evidence_state(self.key, self.review_status, self.successor, self.role)


@dataclass(frozen=True)
class _SearchHit:
    note: _SearchNote
    score: float
    predecessor: str = ""


def _load_search_note(path: Path) -> _SearchNote | None:
    try:
        if not _is_direct_memory_path(path):
            return None
        raw = path.read_text(encoding="utf-8")
        metadata, body = parse_frontmatter(raw) if raw.startswith("---\n") else ({}, raw)
    except (OSError, UnicodeDecodeError, FrontmatterError):
        return None
    section = str(metadata.get("section") or path.stem)
    return _SearchNote(
        path=path,
        key=_section_key(path, section),
        rank_text=note_rank_text(path.stem, metadata, body),
        priority=str(metadata.get("priority") or "medium"),
        updated=str(metadata.get("last_updated") or ""),
        review_status=_retrieval_status(metadata),
        successor=str(metadata.get("superseded_by") or "").strip(),
        role=str(metadata.get("role") or ""),
        body=body,
        first_line=raw[: len(raw) - len(body)].count("\n"),
    )


def _keyword_search_index(
    cwd: str,
    query: str,
    content: list[str],
    max_results: int,
    *,
    semantic: bool,
    repos: list[RelatedRepo],
    index: sqlite3.Connection | None = None,
) -> tuple[list[SearchResult], bool, int] | None:
    from memory_fabric.storage.index import close_quietly, load_search_rows, sync_index

    memory_dir = local_memory_dir(cwd)
    if not memory_dir.exists():
        return None
    conn = index if index is not None else sync_index(cwd)
    if conn is None:
        return None
    try:
        rows = load_search_rows(conn)
        notes = [
            _SearchNote(
                memory_dir / relpath,
                key,
                rank_text,
                priority or "medium",
                updated or "",
                status or "",
                (successor or "").strip(),
                role or "",
                relpath=relpath,
                content_hash=digest or "",
            )
            for relpath, key, rank_text, priority, updated, status, successor, role, digest in rows
            if rank_text and rank_text.strip()
        ]
        if not notes:
            return None

        hits, phrase_hit = _rank_notes(query, content, notes)
        if semantic:
            _blend_semantic_hits(conn, query, content, notes, hits)
    finally:
        if index is None:
            close_quietly(conn)
    global_root = global_memory_dir()
    if global_root.exists():
        raw, _ = _keyword_search_python(content, [global_root], _CANDIDATE_CAP)
        global_hits, global_phrase = _rank_notes(query, content, _load_candidates(raw))
        hits.update(global_hits)
        phrase_hit = phrase_hit or global_phrase
    related_phrase = _include_related_hits(repos, query, content, hits)
    return _search_results(hits, content, max_results), phrase_hit or related_phrase, len(notes)


def _include_related_hits(
    repos: list[RelatedRepo],
    query: str,
    terms: list[str],
    hits: dict[Path, _SearchHit],
) -> bool:
    phrase_hit = False
    for repo in repos:
        notes = [
            replace(note, source=repo.label)
            for path in repo.notes()
            if (note := _load_search_note(path)) is not None
        ]
        related_hits, matched_phrase = _rank_notes(query, terms, notes)
        hits.update(related_hits)
        phrase_hit |= matched_phrase
    return phrase_hit


@lru_cache(maxsize=1024)
def _rank_tokens(text: str) -> tuple[str, ...]:
    # The index refreshes rank text from disk; changed text always has a new cache key.
    return tuple(tokenize(text))


def _rank_notes(
    query: str, terms: list[str], notes: list[_SearchNote]
) -> tuple[dict[Path, _SearchHit], bool]:
    docs = [_rank_tokens(note.rank_text) for note in notes]
    scores = bm25_scores(terms, docs)
    exact = identifiers(terms)
    by_path = {note.path: note for note in notes}
    hits: dict[Path, _SearchHit] = {}
    successors: dict[Path, _SearchHit] = {}
    phrase_hit = False
    for note, raw, words in zip(notes, scores, docs, strict=True):
        if raw <= 0 or not topical_match(terms, exact, set(words), note.path.stem):
            continue
        if note.state == "broken":
            continue
        score = blended_score(
            raw,
            note.priority,
            note.updated,
            key=note.key,
            query_present=True,
            role=note.role,
        )
        if _contains_phrase(query, note.rank_text):
            score *= _PHRASE_BOOST
            phrase_hit = True
        hits[note.path] = _SearchHit(note, score)
        if note.state == "closed":
            target = _follow_successor(note, by_path)
            if target and (target.path not in successors or score > successors[target.path].score):
                successors[target.path] = _SearchHit(target, score, note.key.removeprefix("store/"))

    for path, hit in successors.items():
        if path in hits:
            hit = replace(hit, score=max(hit.score, hits[path].score))
        hits[path] = hit
    return hits, phrase_hit


def _follow_successor(note: _SearchNote, by_path: dict[Path, _SearchNote]) -> _SearchNote | None:
    if not note.key.startswith("store/"):
        return None
    root = note.path.parents[note.key.count("/") - 1]
    seen = {note.path}
    while note.state == "closed":
        try:
            parts = _validate_store_path(note.successor)
        except ValueError:
            return None
        path = root.joinpath(*parts).with_suffix(".md")
        if (
            path in seen
            or not _is_searchable_memory_path(root.parent, path)
            or not path.resolve().is_relative_to(root.resolve())
        ):
            return None
        seen.add(path)
        target = by_path.get(path) or _load_search_note(path)
        if target is None:
            return None
        note = target
    return note if note.state == "current" else None


def _blend_semantic_hits(
    conn: sqlite3.Connection,
    query: str,
    terms: list[str],
    notes: list[_SearchNote],
    hits: dict[Path, _SearchHit],
) -> None:
    """Refresh changed document vectors and score current evidence against the query."""
    from memory_fabric.storage.index import load_embeddings, save_embeddings
    from memory_fabric.storage.semantic import (
        blend_scores,
        cosine_similarity,
        embed_texts,
        embedding_model_key,
        semantic_available,
    )

    flag = (os.environ.get("MEMORY_FABRIC_SEMANTIC") or "1").strip().lower()
    if flag in {"0", "false", "no", "off"} or identifiers(terms) or not semantic_available():
        return

    current = [note for note in notes if note.state == "current"]
    if not current:
        return
    model = embedding_model_key()
    try:
        query_vectors = embed_texts([query])
        if not query_vectors:
            return
        query_vector = query_vectors[0]
        query_norm = math.hypot(*query_vector)
        hashes = {note.relpath: note.content_hash for note in current}
        cached = load_embeddings(conn, model, hashes, len(query_vector))
        missing = [note for note in current if note.relpath not in cached]
        if missing:
            fresh = embed_texts([note.rank_text for note in missing])
            if fresh and len(fresh[0]) == len(query_vector):
                save_embeddings(
                    conn,
                    model,
                    [
                        (note.relpath, note.content_hash, vector)
                        for note, vector in zip(missing, fresh, strict=True)
                    ],
                )
                cached.update(
                    (note.relpath, (vector, math.hypot(*vector)))
                    for note, vector in zip(missing, fresh, strict=True)
                )
    except (sqlite3.Error, OverflowError, struct.error):
        return

    threshold = 0.55 if hits else 0.35
    for note in current:
        embedding = cached.get(note.relpath)
        if embedding is None:
            continue
        vector, norm = embedding
        cosine = cosine_similarity(query_vector, vector, a_norm=query_norm, b_norm=norm)
        if hit := hits.get(note.path):
            hits[note.path] = replace(
                hit, score=blend_scores(hit.score, cosine, lexical_weight=0.85)
            )
        elif cosine >= threshold:
            hits[note.path] = _SearchHit(note, cosine * 0.5)


def _search_results(
    hits: dict[Path, _SearchHit], terms: list[str], max_results: int
) -> list[SearchResult]:
    ranked = sorted(
        hits.values(), key=lambda hit: (hit.note.state == "current", hit.score), reverse=True
    )
    results: list[SearchResult] = []
    for hit in ranked:
        note = hit.note if hit.note.body is not None else _load_search_note(hit.note.path)
        if note is None or note.state != hit.note.state:
            continue
        if note.state == "closed":
            line = 1
            snippet = "Historical lead (closed). " + (
                f"Closed by `{note.successor}`." if note.successor else "No successor recorded."
            )
        else:
            number, snippet = query_passage(note.body or "", terms, 360)
            line = note.first_line + number
            if not snippet:
                snippet = note.rank_text.strip()[:360]
            if note.state == "historical":
                snippet = f"Historical lead (stale). Verify before applying. {snippet}"
            elif hit.predecessor:
                snippet = f"Successor to `{hit.predecessor}`. {snippet}"
        result: SearchResult = {
            "section": _search_section_label(note.path),
            "path": str(note.path),
            "line": line,
            "snippet": snippet,
            "score": round(hit.score, 6),
        }
        if reference := _store_reference(note.path):
            result["cwd"] = reference["cwd"]
            result["store_path"] = reference["store_path"]
        if note.source:
            result["section"] = f"{note.source} {result['section']}"
            result["backend"] = "python"
        results.append(result)
        if len(results) >= max_results:
            break
    return results


def _load_candidates(paths: list[Path]) -> list[_SearchNote]:
    return [note for path in dict.fromkeys(paths) if (note := _load_search_note(path)) is not None]


def _recover_named_candidates(
    notes: list[_SearchNote],
    terms: list[str],
    roots: list[Path],
    enumerated: dict[Path, list[Path]],
) -> None:
    """Reuse only slots that cannot pass the ranker's topical gate.

    Bound additional body loads by the original candidate count. Filename
    overlap selects candidates, never their final rank or lifecycle state.
    """
    exact = identifiers(terms)
    if len(terms) < 2 or exact:
        return
    spare = [
        i
        for i, note in enumerate(notes)
        if not topical_match(terms, exact, set(_rank_tokens(note.rank_text)), note.path.stem)
    ]
    if not spare:
        return

    known = {note.path for note in notes}
    needles = set(terms)
    named = (
        (-coverage, path)
        for root in roots
        for path in (enumerated[root] if root in enumerated else _searchable_paths(root))
        if (coverage := len(needles.intersection(tokenize(path.stem)))) >= 2 and path not in known
    )
    # Stream names instead of sorting and stat-ing the entire tree again.
    # Break equal-coverage ties by path, independent of traversal order.
    for _, path in heapq.nsmallest(len(notes), named):
        note = _load_search_note(path)
        if note is not None and note.state == "current":
            notes[spare.pop()] = note
            if not spare:
                break


def _keyword_search_rg(
    patterns: list[str], roots: list[Path], max_files: int, *, fixed: bool = False
) -> tuple[list[Path], bool]:
    if not patterns:
        return [], False
    command = [
        "rg",
        "--no-config",
        "--files-with-matches",
        "--null",
        "--ignore-case",
        "--iglob" if os.name == "nt" else "--glob",
        "*.md",
        "--glob",
        "!**/private/**",
        "--glob",
        "!**/snapshots/**",
        "--glob",
        "!**/evals/**",
        "--glob",
        "!**/candidates/**",
        "--glob",
        "!**/consolidated_memory.md",
        "--glob",
        "!**/memory-store/index.md",
        "--glob",
        "!**/memory-store/reviews/**",
    ]
    if fixed:
        command.append("--fixed-strings")
    for pattern in patterns:
        command.extend(["-e", pattern])
    command.extend(str(root) for root in roots)
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5.0,
        )
    except (OSError, subprocess.SubprocessError):
        return [], False
    if completed.returncode not in {0, 1}:
        return [], False

    results: list[Path] = []
    # The ranker reloads each note and builds its own snippet. Avoid buffering
    # every matching line (including potentially very large or private text).
    seen: set[Path] = set()
    for path_key in completed.stdout.split("\0"):
        path = Path(path_key)
        if not path_key or path in seen or not _path_is_searchable(path, roots):
            continue
        if len(results) == max_files:
            return results, True
        seen.add(path)
        results.append(path)
    return results, False


def _keyword_search_python(
    content_tokens: list[str],
    roots: list[Path],
    max_files: int,
    *,
    enumerated: dict[Path, list[Path]] | None = None,
) -> tuple[list[Path], bool]:
    needles = set(content_tokens)
    if not needles:
        return [], False
    results: list[Path] = []
    for root in roots:
        paths = sorted(_searchable_paths(root))
        if enumerated is not None:
            enumerated[root] = paths
        for path in paths:
            if not _is_direct_memory_path(path):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if not needles & set(tokenize(text)):
                continue
            if len(results) == max_files:
                return results, True
            results.append(path)
    return results, False


def _search_section_label(path: Path) -> str:
    """Generate a section label for search results, using store: prefix for store files."""
    parts = path.parts
    for i, part in enumerate(parts):
        if part == "memory-store" and i > 0:
            store_root = Path(*parts[: i + 1])
            try:
                sp = _path_to_store_path(store_root, path)
                return f"store:{sp}"
            except ValueError:
                pass
    return path.stem
