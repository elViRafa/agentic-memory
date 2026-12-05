"""Contradiction detection over the memory store.

Deterministic first (numeric disagreement, polarity on a shared rare word,
explicit reversal / lexical replacement of a named decision). LLM-assisted
when a provider is already in play for a deep dream. Conflicts are surfaced
for review — never silently resolved or deleted.

Field stores (search-sermons scale) showed whole-file digit bags and
folder-as-topic drowning the pack. Claim-level comparison, IDF gates, an
inverted-index candidate walk, and a per-category scan keep doctor/dream
fast while still reaching every top-level folder.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from memory_fabric.storage._claims import (
    _KIND_RANK,
    _MAX_HITS,
    _NEXT_STEP_RE,
    _NUMERIC_BUCKET_CAP,
    _PACK_MAX,
    _PACK_TOKEN_MAX,
    _PAIR_BUDGET,
    _POLARITY_POSTING_CAP,
    _REPLACEMENT_RE,
    _REVERSAL_RE,
    _SAME_TOPIC_JACCARD,
    _STORE_PATH_RE,
    _bugs_vs_other,
    _Claim,
    _claim_index,
    _Entry,
    _generic_tokens,
    _load_entries,
    _Quantity,
    _same_topic_claims,
    _successive_version_pair,
    _top_level_prefix,
)
from memory_fabric.storage._claims import Contradiction as Contradiction
from memory_fabric.storage._shared import (
    _jaccard_similar,
)


def detect_contradictions(memory_root: Path) -> list[Contradiction]:
    """Scan ``memory_root`` and return advisory contradiction records.

    ``memory_root`` is a `.ai-memory/` directory (live or candidate).
    """
    entries = _load_entries(memory_root)
    if not entries:
        return []
    generic = _generic_tokens(entries)
    hits: list[Contradiction] = []
    hits.extend(_detect_numeric(entries, generic))
    hits.extend(_detect_polarity(entries, generic))
    hits.extend(_detect_reversals(entries))
    hits.extend(_detect_replacements(entries))
    hits.extend(_detect_intra_file_next_steps(entries))
    return _dedupe(hits)[:_MAX_HITS]


def format_contradiction(hit: Contradiction) -> str:
    return hit.message


def detect_contradiction_messages(memory_root: Path) -> list[str]:
    return [format_contradiction(hit) for hit in detect_contradictions(memory_root)]


def select_pack_contradictions(
    hits: list[Contradiction], max_n: int = _PACK_MAX
) -> list[Contradiction]:
    """Top-N hits for ``index.md`` frontmatter (reversal > numeric > replacement > polarity)."""
    if max_n <= 0:
        return []
    ranked = sorted(
        hits,
        key=lambda h: (_KIND_RANK.get(h.kind, 9), h.message),
    )
    return ranked[:max_n]


def contradiction_pack_tokens(messages: list[str]) -> int:
    """Token estimate used by eval's contradiction pack cap (chars // 4)."""
    return sum(max(1, len(str(item)) // 4) for item in messages)


def _trim_pack_messages(messages: list[str], *, max_n: int, max_tokens: int) -> list[str]:
    """Drop or shorten strings until the pack fits the eval count and token caps."""
    fitted = [text for text in (str(item).strip() for item in messages) if text][:max_n]
    while fitted and (len(fitted) > 8 or contradiction_pack_tokens(fitted) > max_tokens):
        longest_i = max(range(len(fitted)), key=lambda i: len(fitted[i]))
        item = fitted[longest_i]
        over = contradiction_pack_tokens(fitted) - max_tokens
        if over <= 0 or len(fitted) > 8:
            fitted.pop(longest_i)
            continue
        new_len = len(item) - (over * 4 + 4)
        if new_len < 12:
            fitted.pop(longest_i)
            continue
        fitted[longest_i] = item[:new_len].rstrip()
    return fitted


def pack_contradiction_messages(
    hits: list[Contradiction],
    llm_messages: list[str] | None = None,
    max_n: int = _PACK_MAX,
    max_tokens: int = _PACK_TOKEN_MAX,
) -> tuple[list[str], int]:
    """Return ``(messages_for_index_frontmatter, total_hit_count)``.

    LLM strings that are not already covered by a deterministic hit can fill
    remaining pack slots. Full hit count includes deterministic hits only;
    LLM extras are advisory add-ons for the pack list. The returned messages
    stay under both the entry cap and the eval token cap.
    """
    selected = select_pack_contradictions(hits, max_n=max_n)
    messages = [format_contradiction(h) for h in selected]
    total = len(hits)
    if llm_messages and len(messages) < max_n:
        for raw in llm_messages:
            text = str(raw or "").strip()
            if not text or text in messages:
                continue
            messages.append(text)
            if len(messages) >= max_n:
                break
    return _trim_pack_messages(messages, max_n=max_n, max_tokens=max_tokens), total


def write_contradiction_report(
    memory_root: Path,
    hits: list[Contradiction],
    llm_messages: list[str] | None = None,
) -> Path | None:
    """Write the full advisory list to gitignored ``evals/contradictions.json``."""
    evals = memory_root / "evals"
    try:
        evals.mkdir(parents=True, exist_ok=True)
        payload = {
            "count": len(hits),
            "pack_max": _PACK_MAX,
            "hits": [
                {
                    "store_path_a": h.store_path_a,
                    "store_path_b": h.store_path_b,
                    "kind": h.kind,
                    "message": h.message,
                    "evidence": h.evidence,
                }
                for h in hits
            ],
            "llm_messages": [str(m) for m in (llm_messages or []) if str(m).strip()],
        }
        path = evals / "contradictions.json"
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return path
    except OSError:
        return None


async def enrich_contradictions_with_llm(
    memory_root: Path,
    existing_messages: list[str],
    call_llm: Any,
    context: Any = None,
) -> list[str]:
    """Ask the already-configured LLM about overlapping pairs the net missed.

    Defensive: any parse/provider failure returns ``existing_messages`` unchanged.
    Callers must pass the same ``call_llm`` the dream path is already using so
    tests that mock it keep covering this branch.
    """
    pairs = _unresolved_overlap_pairs(memory_root, existing_messages)
    if not pairs:
        return list(existing_messages)
    prompt = _llm_contradiction_prompt(pairs)
    try:
        raw = await call_llm(
            prompt,
            "You detect contradictions between project-memory files. "
            "Return JSON only. Do not pick a winner.",
            context,
        )
    except Exception:  # noqa: BLE001 - advisory enrichment must never fail a dream.
        return list(existing_messages)
    extra = _parse_llm_contradictions(raw)
    merged = list(existing_messages)
    for item in extra:
        if item and item not in merged:
            merged.append(item)
    return merged


def _detect_numeric(entries: list[_Entry], generic: frozenset[str]) -> list[Contradiction]:
    claims = _claim_index(entries)
    buckets: dict[tuple[str, str], list[tuple[_Claim, _Quantity]]] = defaultdict(list)
    for claim in claims:
        for qty in claim.quantities:
            buckets[(qty.head, qty.unit)].append((claim, qty))

    hits: list[Contradiction] = []
    budgets: Counter[str] = Counter()
    for (head, unit), rows in buckets.items():
        head_is_generic = head in generic
        # Cap large generic buckets; rare heads stay fully comparable within the cap.
        if len(rows) > _NUMERIC_BUCKET_CAP:
            by_cat: dict[str, list[tuple[_Claim, _Quantity]]] = defaultdict(list)
            for row in rows:
                by_cat[_top_level_prefix(row[0].store_path)].append(row)
            groups = [group[:_NUMERIC_BUCKET_CAP] for group in by_cat.values()]
        else:
            groups = [rows]

        for group in groups:
            for i, (claim_a, qty_a) in enumerate(group):
                for claim_b, qty_b in group[i + 1 :]:
                    if claim_a.store_path == claim_b.store_path and claim_a.text == claim_b.text:
                        continue
                    if qty_a.quantity == qty_b.quantity:
                        continue
                    if _successive_version_pair(claim_a.store_path, claim_b.store_path):
                        continue
                    same_folder = _top_level_prefix(claim_a.store_path) == _top_level_prefix(
                        claim_b.store_path
                    )
                    # Shared rare head is itself a topic signal. Generic heads
                    # without a unit are index/noise ("note 3"); with a unit they
                    # still need claim Jaccard. Cross-folder rare heads need topic.
                    if head_is_generic:
                        if not unit:
                            continue
                        if not _jaccard_similar(
                            claim_a.text, claim_b.text, threshold=_SAME_TOPIC_JACCARD
                        ):
                            continue
                    elif not same_folder and not _same_topic_claims(
                        claim_a, claim_b, generic, same_folder=False
                    ):
                        continue
                    cat = _top_level_prefix(claim_a.store_path) or _top_level_prefix(
                        claim_b.store_path
                    )
                    if budgets[cat] >= _PAIR_BUDGET:
                        continue
                    budgets[cat] += 1
                    unit_note = f" {unit}" if unit else ""
                    hits.append(
                        Contradiction(
                            store_path_a=claim_a.store_path,
                            store_path_b=claim_b.store_path,
                            kind="numeric",
                            message=(
                                f"`{claim_a.store_path}` and `{claim_b.store_path}` "
                                f"disagree on `{head}` "
                                f"({qty_a.raw}{unit_note} vs {qty_b.raw}{unit_note}) "
                                "- review for conflict [heuristic]"
                            ),
                            evidence=f"{head}:{qty_a.raw} vs {qty_b.raw}",
                        )
                    )
    return hits


def _detect_polarity(entries: list[_Entry], generic: frozenset[str]) -> list[Contradiction]:
    claims = _claim_index(entries)
    postings: dict[str, list[_Claim]] = defaultdict(list)
    for claim in claims:
        if claim.polarity not in {"pos", "neg"}:
            continue
        for word in claim.content_words:
            if word in generic:
                continue
            postings[word].append(claim)

    # Collect candidate (pair -> best word) so acronyms like DRF beat "django".
    best: dict[tuple[str, str], tuple[tuple[int, int, str], str, _Claim, _Claim]] = {}
    budgets: Counter[str] = Counter()
    for word in sorted(postings, key=_polarity_word_rank):
        rows = postings[word]
        if len(rows) < 2 or len(rows) > _POLARITY_POSTING_CAP:
            continue
        by_cat: dict[str, list[_Claim]] = defaultdict(list)
        for claim in rows:
            by_cat[_top_level_prefix(claim.store_path)].append(claim)
        groups: list[list[_Claim]] = list(by_cat.values())
        if len(by_cat) > 1 and len(rows) <= _POLARITY_POSTING_CAP:
            groups.append(rows)

        for group in groups:
            for i, claim_a in enumerate(group):
                for claim_b in group[i + 1 :]:
                    if claim_a.store_path == claim_b.store_path and claim_a.text == claim_b.text:
                        continue
                    if _bugs_vs_other(claim_a.store_path, claim_b.store_path):
                        continue
                    if claim_a.polarity == claim_b.polarity:
                        continue
                    if word not in claim_a.content_words or word not in claim_b.content_words:
                        continue
                    same_folder = _top_level_prefix(claim_a.store_path) == _top_level_prefix(
                        claim_b.store_path
                    )
                    if not _same_topic_claims(claim_a, claim_b, generic, same_folder=same_folder):
                        continue
                    # Rare shared vocabulary alone over-fires on words like ``llm``.
                    # Require claim overlap so Portuguese/English LoRA pairs still hit
                    # while unrelated decisions that merely mention the same stack do not.
                    if not _jaccard_similar(
                        claim_a.text, claim_b.text, threshold=_SAME_TOPIC_JACCARD
                    ):
                        continue
                    cat = _top_level_prefix(claim_a.store_path) or _top_level_prefix(
                        claim_b.store_path
                    )
                    pair_key = (
                        min(claim_a.store_path, claim_b.store_path),
                        max(claim_a.store_path, claim_b.store_path),
                    )
                    rank = _polarity_word_rank(word)
                    prev = best.get(pair_key)
                    if prev is not None and prev[0] <= rank:
                        continue
                    if prev is None:
                        if budgets[cat] >= _PAIR_BUDGET:
                            continue
                        budgets[cat] += 1
                    best[pair_key] = (rank, word, claim_a, claim_b)

    hits: list[Contradiction] = []
    for _pair, (_rank, word, claim_a, claim_b) in best.items():
        hits.append(
            Contradiction(
                store_path_a=claim_a.store_path,
                store_path_b=claim_b.store_path,
                kind="polarity",
                message=(
                    f"`{claim_a.store_path}` and `{claim_b.store_path}` disagree "
                    f"about `{word}` ({claim_a.polarity} vs {claim_b.polarity}) "
                    "- review for conflict [polarity]"
                ),
                evidence=word,
            )
        )
    return hits


def _polarity_word_rank(word: str) -> tuple[int, int, str]:
    """Prefer short acronyms / snake_case idents as polarity evidence."""
    if "_" in word:
        return (1, -len(word), word)
    if 2 <= len(word) <= 6:
        return (0, len(word), word)
    return (2, -len(word), word)


def _detect_reversals(entries: list[_Entry]) -> list[Contradiction]:
    hits: list[Contradiction] = []
    claims = _claim_index(entries)
    for later in claims:
        for match in _REVERSAL_RE.finditer(later.text):
            ref = match.group("ref")
            for earlier in entries:
                if earlier.store_path == later.store_path:
                    continue
                if not _mentions_decision_ref(earlier, ref):
                    continue
                hits.append(
                    Contradiction(
                        store_path_a=earlier.store_path,
                        store_path_b=later.store_path,
                        kind="reversal",
                        message=(
                            f"`{later.store_path}` reverses `{earlier.store_path}` "
                            f"({ref}) - review for conflict [reversal]"
                        ),
                        evidence=ref,
                    )
                )
    return hits


def _detect_replacements(entries: list[_Entry]) -> list[Contradiction]:
    hits: list[Contradiction] = []
    known_paths = {entry.store_path.casefold() for entry in entries}
    for entry in entries:
        for claim in entry.claims:
            if not _REPLACEMENT_RE.search(claim.text):
                continue
            for match in _STORE_PATH_RE.finditer(claim.text):
                target = match.group(1).replace("\\", "/")
                # Skip the claiming file naming itself.
                if target.casefold() == entry.store_path.casefold():
                    continue
                # Prefer real store paths; still emit when the slug looks like one.
                if "/" not in target:
                    continue
                evidence = target
                if known_paths and target.casefold() not in known_paths:
                    # Still advisory — path may point at a live note not in the
                    # capped scan window, or at a handoff the writer named.
                    pass
                hits.append(
                    Contradiction(
                        store_path_a=entry.store_path,
                        store_path_b=target,
                        kind="replacement",
                        message=(
                            f"`{entry.store_path}` names `{target}` as a replacement "
                            "- review for conflict [replacement]"
                        ),
                        evidence=evidence,
                    )
                )
    return hits


_NEXT_STEP_SEARCH_RE = re.compile(
    r"(?:^|:\s*)(?:next|pr[oó]ximo)\s*:\s*(.+)$",
    re.IGNORECASE,
)


def _next_step_remainder(claim_text: str) -> str | None:
    """Return the remainder after a Next:/Próximo: cue, else None."""
    match = _NEXT_STEP_SEARCH_RE.search(claim_text.strip())
    if not match:
        match = _NEXT_STEP_RE.match(claim_text.strip())
    if not match:
        return None
    remainder = match.group(1).strip()
    return remainder or None


def _detect_intra_file_next_steps(entries: list[_Entry]) -> list[Contradiction]:
    """Flag successive 'Next:' / 'Próximo:' directives inside one posture file."""
    hits: list[Contradiction] = []
    for entry in entries:
        nexts = [
            rem.casefold()
            for claim in entry.claims
            if (rem := _next_step_remainder(claim.text)) is not None
        ]
        seen: set[str] = set()
        for i, rem_a in enumerate(nexts):
            for rem_b in nexts[i + 1 :]:
                if rem_a == rem_b:
                    continue
                key = "|".join(sorted((rem_a, rem_b)))
                if key in seen:
                    continue
                seen.add(key)
                hits.append(
                    Contradiction(
                        store_path_a=entry.store_path,
                        store_path_b=entry.store_path,
                        kind="polarity",
                        message=(
                            f"`{entry.store_path}` lists successive next steps "
                            f"({rem_a} vs {rem_b}) - review for conflict [intra-file]"
                        ),
                        evidence=f"{rem_a} vs {rem_b}",
                    )
                )
    return hits


def _mentions_decision_ref(entry: _Entry, ref: str) -> bool:
    blob = f"{entry.title}\n{entry.body}"
    if ref.isdigit():
        pat = re.compile(rf"\b(?:prd|adr|rfc)[\s_-]*{re.escape(ref)}\b", re.IGNORECASE)
        if pat.search(blob):
            return True
        slug = entry.store_path.rsplit("/", 1)[-1]
        return ref in slug
    needle = ref.casefold()
    return needle in entry.store_path.casefold() or needle in entry.title.casefold()


def _dedupe(hits: list[Contradiction]) -> list[Contradiction]:
    seen: set[tuple[str, str, str]] = set()
    unique: list[Contradiction] = []
    for hit in hits:
        key = (
            min(hit.store_path_a, hit.store_path_b),
            max(hit.store_path_a, hit.store_path_b),
            hit.kind,
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(hit)
    return unique


def _unresolved_overlap_pairs(
    memory_root: Path, existing_messages: list[str]
) -> list[tuple[_Entry, _Entry]]:
    entries = _load_entries(memory_root)
    already = " ".join(existing_messages)
    generic = _generic_tokens(entries)
    pairs: list[tuple[_Entry, _Entry]] = []
    for i, a in enumerate(entries):
        for b in entries[i + 1 :]:
            if a.store_path in already and b.store_path in already:
                continue
            # File-level topic: any claim pair that shares a rare token or Jaccard.
            related = False
            for ca in a.claims:
                for cb in b.claims:
                    same_folder = _top_level_prefix(a.store_path) == _top_level_prefix(b.store_path)
                    if _same_topic_claims(ca, cb, generic, same_folder=same_folder):
                        related = True
                        break
                if related:
                    break
            if not related:
                continue
            if not _jaccard_similar(a.body, b.body, threshold=0.3):
                continue
            pairs.append((a, b))
            if len(pairs) >= 6:
                return pairs
    return pairs


def _llm_contradiction_prompt(pairs: list[tuple[_Entry, _Entry]]) -> str:
    blocks = []
    for a, b in pairs:
        blocks.append(f"A `{a.store_path}`:\n{a.body[:400]}\n\nB `{b.store_path}`:\n{b.body[:400]}")
    joined = "\n\n---\n\n".join(blocks)
    return (
        "Compare each pair of project-memory excerpts. List only real contradictions "
        "(opposing decisions, reversed requirements, incompatible numbers). "
        "Do not choose a winner and do not invent conflicts.\n\n"
        f"{joined}\n\n"
        'Return JSON: {"contradictions": ["`path-a` and `path-b`: description [llm]", ...]}'
    )


def _parse_llm_contradictions(raw: str) -> list[str]:
    if not raw or not raw.strip():
        return []
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return []
    if isinstance(data, list):
        values = data
    elif isinstance(data, dict):
        values = data.get("contradictions") or []
    else:
        return []
    out: list[str] = []
    for item in values:
        if isinstance(item, str) and item.strip():
            msg = item.strip()
            if "[llm]" not in msg:
                msg = f"{msg} [llm]"
            out.append(msg)
    return out
