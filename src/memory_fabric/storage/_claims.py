"""Extract normalized claims and quantities from memory notes."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.storage._shared import (
    _is_generated_file,
    _is_ignored_local_memory_path,
    _iter_markdown_files,
    _jaccard_similar,
    _path_to_store_path,
)
from memory_fabric.storage.ranking import tokenize

# Cap files loaded per top-level category (not a global alphabetical stop).
_SCAN_LIMIT = 150
# Deep claim-pair comparisons per category: same cost as a 150-file pair walk.
_PAIR_BUDGET = _SCAN_LIMIT * (_SCAN_LIMIT - 1) // 2
_MAX_HITS = 50
_PACK_MAX = 5
_PACK_TOKEN_MAX = 150
_GENERIC_IDENT_FRAC = 0.25
_SAME_TOPIC_JACCARD = 0.25
_NUMERIC_BUCKET_CAP = 32
_POLARITY_POSTING_CAP = 24
# Decimals allow 1 or 2 fractional digits (0.46 / 0,46). Longer comma groups
# like ``147,163`` are two integers (line cites), not one decimal.
_NUMBER_TOKEN_RE = re.compile(r"\d+(?:[.,]\d{1,2})?(?!\d)")
_HEX_RE = re.compile(r"^[0-9a-f]{7,}$", re.IGNORECASE)
_YEAR_RE = re.compile(r"^(?:19|20)\d{2}$")
_UNIT_RE = re.compile(
    r"^(?:%|ms|s|sec|secs|second|seconds|min|mins|minute|minutes|"
    r"h|hr|hrs|hour|hours|gb|gib|mb|mib|kb|kib|b|bytes)$",
    re.IGNORECASE,
)
_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_BULLET_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_IDENT_RE = re.compile(
    r"\b("
    r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+"
    r"|[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+"
    r"|[A-Z][a-z0-9]+(?:[A-Z][a-zA-Z0-9]+)+"
    r"|[A-Z]{2,6}"
    r")\b"
)
_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "to",
        "for",
        "and",
        "or",
        "in",
        "on",
        "at",
        "by",
        "with",
        "from",
        "as",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "this",
        "that",
        "these",
        "those",
        "it",
        "its",
        "not",
        "no",
        "do",
        "does",
        "did",
        "we",
        "our",
        "you",
        "your",
        "they",
        "their",
        "de",
        "da",
        "dos",
        "das",
        "em",
        "na",
        "nos",
        "nas",
        "para",
        "por",
        "com",
        "sem",
        "um",
        "uma",
        "que",
        "se",
        "os",
        "o",
        "e",
        "ou",
        "ao",
        "aos",
        "vs",
        "via",
        "per",
        # Polarity cue lemmas — never polarity *evidence*.
        "use",
        "uses",
        "using",
        "usar",
        "usa",
        "add",
        "adds",
        "added",
        "adding",
        "enable",
        "enabled",
        "must",
        "always",
        "require",
        "required",
        "adopt",
        "keep",
        "introduce",
        "implement",
        "chose",
        "choose",
        "chosen",
        "deve",
        "sempre",
        "obrigatorio",
        "avoid",
        "never",
        "deprecated",
        "removed",
        "reverted",
        "without",
        "disabled",
        "dropped",
        "banned",
        "forbidden",
        "withdrawn",
        "nunca",
        "jamais",
        "evite",
        "proibido",
        "nao",
    }
)
_STOP_IDENTS = frozenset(
    {
        "AND",
        "THE",
        "FOR",
        "NOT",
        "YES",
        "ALL",
        "ANY",
        "BUT",
        "CAN",
        "MAY",
        "API",
        "URL",
        "URI",
        "HTTP",
        "JSON",
        "YAML",
        "HTML",
        "CSS",
        "SQL",
        "CLI",
        "MCP",
        "TTL",
        "UTC",
        "ADR",
        "PRD",
        "RFC",
        "UUID",
        "GIT",
        "TODO",
        "NOTE",
        "FIXME",
    }
)
_NEG_RE = re.compile(
    r"\b(?:"
    r"do\s+not|don't|does\s+not|must\s+not|no\s+longer|never|"
    r"avoid|deprecated?|removed?|reverted?|revers(?:e|es|ed|al)|"
    r"superseded?|instead\s+of|without|disabled?|dropped?|"
    r"banned?|forbidden|withdrawn|not\s+(?:use|add|enable)|"
    r"do\s+not\s+(?:use|add|enable)|"
    r"n[aã]o|nunca|jamais|evite|proibido|sem"
    r")\b",
    re.IGNORECASE,
)
_POS_RE = re.compile(
    r"\b(?:"
    r"use|uses|using|add|adds|added|adding|enable|enabled|must|always|"
    r"require|required|adopt|keep|introduce|implement|chose|choose|chosen|"
    r"usar|usa|deve|sempre|obrigat[oó]rio|obrigatorio"
    r")\b",
    re.IGNORECASE,
)
_REVERSAL_RE = re.compile(
    r"(?:revers(?:e|es|ed|al)|supersed(?:e|es|ed)|retract(?:s|ed)|rolls?\s+back)\s+"
    r"(?:of\s+)?"
    r"(?:(?:PRD|ADR|RFC|decision)\s*)?#?\s*"
    r"(?P<ref>\d{2,}|\w[\w-]{2,})",
    re.IGNORECASE,
)
_REPLACEMENT_RE = re.compile(
    r"(?:"
    r"superseded\s+pointer|"
    r"superseded\s+by|supersedes|replaced\s+by|no\s+longer\s+use|"
    r"substitu[ií]do\s+por|n[aã]o\s+usar\s+mais"
    r")",
    re.IGNORECASE,
)
_STORE_PATH_RE = re.compile(
    r"\b([a-z0-9][a-z0-9_-]*(?:/[a-z0-9][a-z0-9_-]*)+)\b",
    re.IGNORECASE,
)
_NEXT_STEP_RE = re.compile(
    r"^(?:next|pr[oó]ximo)\s*:\s*(.+)$",
    re.IGNORECASE,
)
# Normalize successive wave/version tokens so s2 vs s3 is evolution, not conflict.
_VERSION_TOKEN_RE = re.compile(
    r"(?:^|[-_/])(?:s|v|wave|phase|step|epoch|round)[-_]?\d+(?=$|[-_/])",
    re.IGNORECASE,
)
_SKIP_TOP = frozenset({"episodic", "failures", "reviews"})
_KIND_RANK = {"reversal": 0, "numeric": 1, "replacement": 2, "llm": 3, "polarity": 4}
ContradictionKind = Literal["numeric", "polarity", "reversal", "replacement", "llm"]


@dataclass(frozen=True)
class Contradiction:
    store_path_a: str
    store_path_b: str
    kind: ContradictionKind
    message: str
    evidence: str = ""


@dataclass(frozen=True)
class _Quantity:
    head: str
    quantity: str
    unit: str
    raw: str


@dataclass
class _Claim:
    text: str
    store_path: str
    title: str
    tokens: frozenset[str]
    polarity: str  # "pos" | "neg" | ""
    quantities: tuple[_Quantity, ...]
    content_words: frozenset[str]


@dataclass
class _Entry:
    store_path: str
    title: str
    body: str
    claims: list[_Claim] = field(default_factory=list)


def _load_entries(memory_root: Path) -> list[_Entry]:
    store_root = memory_root / "memory-store"
    if not store_root.is_dir():
        return []
    entries: list[_Entry] = []
    per_category: Counter[str] = Counter()
    for path in sorted(_iter_markdown_files(store_root)):
        if path.name == "index.md" or _is_generated_file(path):
            continue
        if _is_ignored_local_memory_path(memory_root, path):
            continue
        relative = path.relative_to(store_root)
        if relative.parts and relative.parts[0] in _SKIP_TOP:
            continue
        top = relative.parts[0].casefold() if relative.parts else ""
        if per_category[top] >= _SCAN_LIMIT:
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        if not body.strip():
            continue
        store_path = _path_to_store_path(store_root, path)
        title = str(metadata.get("title") or path.stem)
        claims = _split_claims(body, store_path=store_path, title=title)
        if not claims:
            continue
        entries.append(_Entry(store_path=store_path, title=title, body=body, claims=claims))
        per_category[top] += 1
    return entries


def _split_claims(body: str, *, store_path: str, title: str) -> list[_Claim]:
    text = _FENCE_RE.sub(" ", body)
    claims: list[_Claim] = []
    heading = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
            continue
        line = _BULLET_RE.sub("", line)
        pieces = [p.strip() for p in _SENTENCE_SPLIT_RE.split(line) if p.strip()]
        for piece in pieces:
            claim_text = f"{heading}: {piece}" if heading else piece
            claim = _build_claim(claim_text, store_path=store_path, title=title)
            if claim is not None:
                claims.append(claim)
    return claims


def _build_claim(text: str, *, store_path: str, title: str) -> _Claim | None:
    tokens = tokenize(text)
    if not tokens:
        return None
    polarity = _claim_polarity(text)
    quantities = tuple(_extract_quantities(text))
    content_words = frozenset(
        tok
        for tok in tokens
        if len(tok) > 2
        and tok not in _STOP_WORDS
        and not _NUMBER_TOKEN_RE.fullmatch(tok)
        and tok.upper() not in _STOP_IDENTS
    )
    # Also attach CamelCase / snake_case idents so polarity on DRF still works.
    for match in _IDENT_RE.finditer(text):
        raw = match.group(1)
        if raw.upper() in _STOP_IDENTS:
            continue
        key = raw.casefold()
        if len(key) < 3:
            continue
        content_words = content_words | {key}
    return _Claim(
        text=text,
        store_path=store_path,
        title=title,
        tokens=frozenset(tokens),
        polarity=polarity,
        quantities=quantities,
        content_words=content_words,
    )


def _claim_polarity(text: str) -> str:
    has_neg = bool(_NEG_RE.search(text))
    has_pos = bool(_POS_RE.search(text))
    if has_neg:
        return "neg"
    if has_pos:
        return "pos"
    return ""


def _extract_quantities(text: str) -> list[_Quantity]:
    """Pull ``(head, quantity, unit)`` triples from a claim.

    Quantity regex runs on the raw claim so ``0.46`` / ``0,46`` stay one value.
    Head is the nearest content token before the number.
    """
    found: list[_Quantity] = []
    for match in _NUMBER_TOKEN_RE.finditer(text):
        raw = match.group(0)
        if _YEAR_RE.fullmatch(raw) or _HEX_RE.fullmatch(raw):
            continue
        # Map the match onto the tokenized stream to find the head.
        before = text[: match.start()]
        before_tokens = tokenize(before)
        head = ""
        for prev in reversed(before_tokens):
            if prev in _STOP_WORDS or _NUMBER_TOKEN_RE.fullmatch(prev):
                continue
            if len(prev) <= 1:
                continue
            head = prev
            break
        if not head:
            continue
        after = text[match.end() :]
        after_tokens = tokenize(after)
        unit = ""
        if after_tokens and _UNIT_RE.fullmatch(after_tokens[0]):
            unit = after_tokens[0].casefold()
        quantity = raw.replace(",", ".")
        # Integers with no unit are usually indexes, line cites, or counts — not
        # decision metrics. Keep decimals (refusal 0.46) and united values (3600 s).
        if not unit and "." not in quantity:
            continue
        found.append(_Quantity(head=head, quantity=quantity, unit=unit, raw=raw))
    return found


def _generic_tokens(entries: list[_Entry]) -> frozenset[str]:
    """Content words that appear in enough files to be vocabulary, not a decision."""
    if len(entries) < 4:
        return frozenset()
    counts: Counter[str] = Counter()
    for entry in entries:
        words: set[str] = set()
        for claim in entry.claims:
            words.update(claim.content_words)
        for word in words:
            counts[word] += 1
    threshold = max(2, int(len(entries) * _GENERIC_IDENT_FRAC + 0.999))
    return frozenset(word for word, n in counts.items() if n >= threshold)


def _top_level_prefix(store_path: str) -> str:
    parts = [p for p in store_path.replace("\\", "/").strip("/").split("/") if p]
    return parts[0].casefold() if parts else ""


def _same_topic_claims(a: _Claim, b: _Claim, generic: frozenset[str], *, same_folder: bool) -> bool:
    """Folder alone is not enough; require a rare shared token or claim Jaccard."""
    shared = (a.content_words & b.content_words) - generic
    if shared:
        return True
    if _jaccard_similar(a.text, b.text, threshold=_SAME_TOPIC_JACCARD):
        return True
    # Cross-folder pairs still need the overlap above; same_folder only filters
    # which candidates the index produces — never a sufficient gate by itself.
    _ = same_folder
    return False


def _normalize_versioned_path(store_path: str) -> str:
    text = store_path.replace("\\", "/").casefold()
    return _VERSION_TOKEN_RE.sub("-N", text)


def _successive_version_pair(a: str, b: str) -> bool:
    """True when paths differ only by wave/version tokens (s2 vs s3, v2 vs v3)."""
    na = _normalize_versioned_path(a)
    nb = _normalize_versioned_path(b)
    if na != nb:
        return False
    return a.replace("\\", "/").casefold() != b.replace("\\", "/").casefold()


def _bugs_vs_other(a: str, b: str) -> bool:
    pa = _top_level_prefix(a)
    pb = _top_level_prefix(b)
    return (pa == "bugs") != (pb == "bugs") and (pa == "bugs" or pb == "bugs")


def _claim_index(entries: list[_Entry]) -> list[_Claim]:
    claims: list[_Claim] = []
    for entry in entries:
        claims.extend(entry.claims)
    return claims
