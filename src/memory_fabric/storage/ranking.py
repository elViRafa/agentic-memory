"""Shared relevance ranking for context assembly and keyword search.

Okapi BM25 over Unicode-aware tokens, blended with priority and recency.
One ranker serves both ``read_combined_context`` and ``keyword_search`` so
the two relevance systems cannot disagree.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime

WORD_PATTERN = re.compile(r"\w+", re.UNICODE)
_NON_ASCII = re.compile(r"[^\x00-\x7f]+")

PRIORITY_WEIGHTS = {"high": 1.0, "medium": 0.6, "low": 0.3}
K1 = 1.2
B = 0.75
RECENCY_HALF_LIFE_DAYS = 90.0
RECENCY_FLOOR = 0.3

# Passive per-commit captures are raw material for dreaming, not answers.
_COMMITS_MARKERS = ("/episodic/commits/", "episodic/commits/")
# Handoffs go stale in days, not quarters — 90-day half-life made a week-old
# ``s3-handoff`` tie the live ``next-session-handoff``.
HANDOFF_RECENCY_HALF_LIFE_DAYS = 14.0
_COMPLETE_STEM_RE = re.compile(r"(?:^|/)([^/]*-complete)(?:\.md)?$", re.IGNORECASE)
_V2_STEM_RE = re.compile(r"(?:^|/)([^/]*-v2-[^/]*)(?:\.md)?$", re.IGNORECASE)
_LIVE_STEM_RE = re.compile(
    r"(?:^|/)(next-session-handoff|current|current-posture(?:-[^/]*)?)(?:\.md)?$",
    re.IGNORECASE,
)
_LIFECYCLE_KEY_RE = re.compile(
    r"handoff|complete|next-session|(?:^|/)current(?:-posture)?(?:-[^/]*)?(?:\.md)?$",
    re.IGNORECASE,
)


def tokenize(text: str) -> list[str]:
    """Unicode-aware tokens: NFKD, casefold, ``\\w+``.

    Accented languages (Portuguese ``seção``, ``importação``) survive as
    base letters so they rank at all — the same defect class as ASCII slugs.
    """
    return WORD_PATTERN.findall(fold_text(text))


def fold_text(text: str) -> str:
    if text.isascii():
        return text.casefold()
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = _NON_ASCII.sub(
        lambda match: "".join(ch for ch in match[0] if not unicodedata.combining(ch)),
        decomposed,
    )
    return stripped.casefold()


def slugify(text: str, max_chars: int = 60) -> str:
    """NFKD-transliterate then keep ``a-z0-9-``, matching store-path charset.

    ``seção de importação`` → ``secao-de-importacao`` (not ``se-o-de-importa-o``).
    """
    nfkd = unicodedata.normalize("NFKD", text.strip())
    ascii_text = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.casefold()).strip("-")
    if max_chars > 0:
        slug = slug[:max_chars].rstrip("-")
    return slug


def priority_weight(priority: str | None) -> float:
    return PRIORITY_WEIGHTS.get((priority or "medium").strip().lower(), 0.6)


def recency_weight(
    last_updated: str | None, *, half_life_days: float = RECENCY_HALF_LIFE_DAYS
) -> float:
    """Exponential decay on ``last_updated``. Missing/unparseable dates are neutral."""
    if not last_updated:
        return 0.5
    try:
        dt = datetime.fromisoformat(str(last_updated).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        age_days = max(
            0.0,
            (datetime.now(UTC) - dt.astimezone(UTC)).total_seconds() / 86400.0,
        )
        if half_life_days <= 0:
            return 1.0
        decay = RECENCY_FLOOR + (1.0 - RECENCY_FLOOR) * math.exp(
            -age_days * math.log(2) / half_life_days
        )
        return decay
    except (ValueError, TypeError, OverflowError):
        return 0.5


def is_commit_capture(key: str) -> bool:
    """True for per-commit episodic captures (``episodic/commits/**``)."""
    normalized = key.replace("\\", "/")
    return any(marker in normalized for marker in _COMMITS_MARKERS)


def category_penalty(key: str) -> float:
    """Deprioritize history roles and per-commit captures for current packs."""
    if is_commit_capture(key):
        return 0.05
    from memory_fabric.storage.close import is_history_role, role_for_section_key

    if is_history_role(role_for_section_key(key)):
        return 0.1
    return 1.0


def _normalized_key(key: str) -> str:
    return (key or "").replace("\\", "/").strip("/")


def lifecycle_penalty(key: str, *, role: str | None = None) -> float:
    """Boost live handoffs; bury completed waves and historical v2 copies.

    BM25 treats every file that says ``handoff`` as equal. Field stores keep
    ``*-complete`` and ``cpt-v2-next-session-handoff`` at priority=high, so
    recency alone (90-day half-life) cannot break the tie.

    ``role: posture`` (or a ``current-posture`` stem) gets the live boost even
    when the filename is not ``next-session-handoff``.
    """
    if (role or "").strip().lower() == "posture":
        return 1.3
    text = _normalized_key(key)
    if _COMPLETE_STEM_RE.search(text):
        return 0.2
    if _LIVE_STEM_RE.search(text):
        return 1.3
    if _V2_STEM_RE.search(text):
        return 0.4
    return 1.0


def review_status_penalty(
    review_status: str | None,
    *,
    role: str | None = None,
    superseded_by: str | None = None,
) -> float:
    """Omit stale / broken-evidence from query packs (score → 0); keep readable via tools.

    Age-only ``stale`` on standing roles (no ``superseded_by``) does not hide
    the file — age is not truth for decisions / steering / schemas / architecture.
    """
    status = (review_status or "").strip().lower()
    if status == "broken-evidence":
        return 0.0
    if status == "stale":
        from memory_fabric.storage.close import is_standing_role

        if is_standing_role(role) and not (superseded_by or "").strip():
            return 1.0
        return 0.0
    return 1.0


def superseded_penalty(superseded_by: str | None) -> float:
    """Omit superseded files from packs (score → 0); keep readable via tools."""
    target = (superseded_by or "").strip()
    if target:
        return 0.0
    return 1.0


def query_map_penalty(key: str, *, query_present: bool) -> float:
    """With a query, generated maps must not outrank the matching store hit."""
    if not query_present:
        return 1.0
    from memory_fabric.diary.roles import classify_role

    return 0.15 if classify_role(key) == "map" else 1.0


def _half_life_for_key(key: str, *, role: str | None = None) -> float:
    """Standing decisions do not decay by edit age. Handoffs use 14 days."""
    from memory_fabric.storage.close import is_standing_role, role_for_section_key

    resolved = role_for_section_key(key, role=role)
    if is_standing_role(resolved):
        # half_life_days <= 0 → recency_weight returns 1.0 (no decay).
        return 0.0
    text = _normalized_key(key)
    if _LIFECYCLE_KEY_RE.search(text) or resolved == "posture":
        return HANDOFF_RECENCY_HALF_LIFE_DAYS
    return RECENCY_HALF_LIFE_DAYS


def bm25_scores(
    query_tokens: Sequence[str],
    documents: Sequence[Sequence[str]],
    *,
    k1: float = K1,
    b: float = B,
) -> list[float]:
    """Okapi BM25 scores for each document. IDF is computed from *documents*."""
    n = len(documents)
    if n == 0:
        return []
    if not query_tokens:
        return [0.0] * n

    unique_q = list(dict.fromkeys(query_tokens))
    df: dict[str, int] = dict.fromkeys(unique_q, 0)
    frequencies = []
    for tokens in documents:
        if len(unique_q) <= 4:
            # Built-in sequence counting keeps the short-query scan in C.
            tf = {term: count for term in unique_q if (count := tokens.count(term))}
        else:
            tf = {}
            for term in tokens:
                if term in df:
                    tf[term] = tf.get(term, 0) + 1
        for term in tf:
            df[term] += 1
        frequencies.append(tf)

    avgdl = sum(len(doc) for doc in documents) / n
    # Plus-1 RSJ IDF so a term that appears in every doc still scores.
    weights = [
        (term, math.log((n - df[term] + 0.5) / (df[term] + 0.5) + 1.0))
        for term in unique_q
        if df[term]
    ]
    scores: list[float] = []
    for tokens, tf in zip(documents, frequencies, strict=True):
        dl = len(tokens) or 1
        score = 0.0
        for term, idf in weights:
            freq = tf.get(term, 0)
            if not freq:
                continue
            denom = freq + k1 * (1.0 - b + b * dl / (avgdl or 1.0))
            if denom:
                score += idf * (freq * (k1 + 1.0)) / denom
        scores.append(score)
    return scores


def blended_score(
    bm25: float,
    priority: str | None,
    last_updated: str | None,
    *,
    key: str = "",
    query_present: bool = False,
    review_status: str | None = None,
    superseded_by: str | None = None,
    role: str | None = None,
) -> float:
    """``bm25 * priority * recency * category * lifecycle * status * map-query``."""
    raw = bm25 if bm25 > 0 else 0.0
    if query_present:
        # Unmatched files must not keep the old "base = 1.0" no-query behavior
        # or generated maps with zero BM25 still consume the query pack.
        if raw <= 0:
            return 0.0
        base = raw
    else:
        # No-query / zero-BM25 still needs a priority*recency order so a high
        # architecture map outranks a low resolved-debt entry.
        base = raw if raw > 0 else 1.0
    from memory_fabric.storage.close import role_for_section_key

    resolved_role = role_for_section_key(key, role=role) if key else (role or None)
    return (
        base
        * priority_weight(priority)
        * recency_weight(last_updated, half_life_days=_half_life_for_key(key, role=role))
        * category_penalty(key)
        * lifecycle_penalty(key, role=role)
        * review_status_penalty(review_status, role=resolved_role, superseded_by=superseded_by)
        * superseded_penalty(superseded_by)
        * query_map_penalty(key, query_present=query_present)
    )


def token_jaccard(a: str, b: str, *, min_tokens: int = 2) -> float:
    """Jaccard overlap of Unicode tokens. Used as failure-signature fallback."""
    words_a = set(tokenize(a))
    words_b = set(tokenize(b))
    if len(words_a) < min_tokens or len(words_b) < min_tokens:
        return 0.0
    union = words_a | words_b
    if not union:
        return 0.0
    return len(words_a & words_b) / len(union)
