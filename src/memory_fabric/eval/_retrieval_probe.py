"""Construct and run a lexical sentence retrieval probe."""

from __future__ import annotations

import heapq
import re
import sqlite3
from collections.abc import Iterable, Iterator
from pathlib import Path

from memory_fabric.contracts import EvalCheck
from memory_fabric.eval._shared import (
    _check,
)
from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter

_LONG_PROBE_WORD = re.compile(r"\b\w{8,}")
_PROBE_WORD_LIMIT = 12


def _sentence_search_probe(
    cwd: str, *, store_bodies: Iterable[tuple[Path, str]] | None = None
) -> EvalCheck:
    """Fail when a sentence of a file's own content words does not hit that file.

    Runs with no retrieval fixture. The query is stopwords plus two content
    tokens that are not neighbors on the same line, which is the shape that
    phrase-only search missed in the field.
    """
    from memory_fabric.paths import memory_store_dir
    from memory_fabric.storage.index import close_quietly, load_store_bodies, sync_index

    store = memory_store_dir(cwd)
    if store_bodies is not None:
        return _run_sentence_probe(cwd, store, store_bodies)
    conn = sync_index(cwd)
    try:
        if conn is not None and (indexed := load_store_bodies(conn, store.parent)) is not None:
            return _run_sentence_probe(cwd, store, indexed, conn=conn)
        return _run_sentence_probe(cwd, store, _probe_store_bodies(store))
    finally:
        close_quietly(conn)


def _run_sentence_probe(
    cwd: str,
    store: Path,
    store_bodies: Iterable[tuple[Path, str]],
    *,
    conn: sqlite3.Connection | None = None,
) -> EvalCheck:
    from memory_fabric.storage._evidence import content_tokens
    from memory_fabric.storage._shared import _path_to_store_path
    from memory_fabric.storage.ranking import WORD_PATTERN, fold_text
    from memory_fabric.storage.search import keyword_search

    files: list[tuple[Path, str, list[str]]] = []
    doc_freq: dict[str, int] = {}
    for path, body in store_bodies:
        folded = fold_text(body)
        # Only the longest distinct words matter. Shorter words cannot make
        # the shortlist when the file already has enough long content words.
        tokens = content_tokens(_LONG_PROBE_WORD.findall(folded))
        if len(tokens) < _PROBE_WORD_LIMIT:
            tokens = content_tokens(WORD_PATTERN.findall(folded))
        unique = heapq.nlargest(_PROBE_WORD_LIMIT, tokens, key=len)
        if len(unique) < 2:
            continue
        files.append((path, folded, unique))
        for token in unique:
            doc_freq[token] = doc_freq.get(token, 0) + 1

    chosen: tuple[int, str, str, str] | None = None
    best_score = float("inf")
    for path, folded, unique in files:
        adjacent = None
        for index, left in enumerate(unique):
            for right in unique[index + 1 :]:
                score = doc_freq[left] + doc_freq[right]
                if score >= best_score:
                    continue
                if adjacent is None:
                    adjacent = _adjacent_word_pairs(folded, set(unique))
                if (left, right) in adjacent or (right, left) in adjacent:
                    continue
                best_score = score
                chosen = (score, _path_to_store_path(store, path), left, right)
        if best_score == 2:
            break
    if chosen is None:
        return _check(
            "sentence_search_probe",
            "pass",
            "info",
            "No store file has two content words on separate lines to probe.",
            "Add a memory whose content words are not one fixed phrase.",
        )

    _score, store_path, left, right = chosen
    query = f"how does the {left} relate to {right}"
    results = keyword_search(cwd, query, max_results=10, semantic=False, _index=conn)
    hit_paths = []
    for result in results:
        section = result.get("section") or ""
        if section.startswith("store:"):
            hit_paths.append(section[len("store:") :])
    if store_path in hit_paths:
        return _check(
            "sentence_search_probe",
            "pass",
            "info",
            f"Sentence search hit `{store_path}` for content words `{left}` and `{right}`.",
            "Keep keyword_search matching content words, not the whole sentence.",
        )
    return _check(
        "sentence_search_probe",
        "fail",
        "high",
        f"Sentence search missed `{store_path}` for query {query!r}; got={hit_paths}.",
        "Match keyword_search on content words so a sentence still finds the file.",
    )


def _probe_store_bodies(store: Path) -> Iterator[tuple[Path, str]]:
    from memory_fabric.storage._shared import _is_searchable_memory_path, _iter_markdown_files

    for path in _iter_markdown_files(store):
        if (
            path.name == "index.md"
            or path.is_symlink()
            or not _is_searchable_memory_path(store.parent, path)
        ):
            continue
        try:
            _metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        yield path, body


def _adjacent_word_pairs(folded: str, words: set[str]) -> set[tuple[str, str]]:
    """Collect shortlisted words separated by horizontal whitespace only."""
    from memory_fabric.storage.ranking import WORD_PATTERN

    pairs = set()
    previous = None
    for match in WORD_PATTERN.finditer(folded):
        if previous is not None and previous[0] in words and match[0] in words:
            gap = folded[previous.end() : match.start()]
            if gap.isspace() and "\n" not in gap:
                pairs.add((previous[0], match[0]))
        previous = match
    return pairs
