"""Resolve Markdown memory conflicts independently of Git."""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from memory_fabric.frontmatter import FrontmatterError, dump_frontmatter, parse_frontmatter
from memory_fabric.storage._shared import CURRENT_SCHEMA_VERSION, PRIORITY_ORDER, _jaccard_similar
from memory_fabric.storage.maps import _body_hash

_IDENTITY_FIELDS = ("section", "store_path")

# `##`..`######` headings delimit the atomic units of a memory file: one written
# fact, decision, or session entry per block.
_HEADING_RE = re.compile(r"^#{2,6}\s+\S")

# Passively captured commit records (`storage/capture.py`). Line-level dedup is
# the wrong tool for these on both counts. Exact match: every record repeats the
# same marker lines by design — `**Files:**`, `- source: passive-capture`, the
# ``` fences around the diffstat — so dropping "duplicates" strips the structure
# off every record but the first. Fuzzy match: the content is file paths and
# diffstats, where two lines being *word-similar* is normal and says nothing
# about them being the same line.
#
# The unit that can actually be deduplicated here is the record, identified by
# the commit hash in its `### commit` heading — which is precisely what
# `_merge_blocks` keys on. So these paths skip the line-level append path
# entirely and merge record by record.
_RECORD_LOG_PREFIX = "episodic/commits/"


def _is_record_log(path_hint: str | None) -> bool:
    """True for record-structured capture logs, which merge by record rather
    than by line (see `_RECORD_LOG_PREFIX`)."""
    if not path_hint:
        return False
    return _RECORD_LOG_PREFIX in str(path_hint).replace("\\", "/")


def _dedupe_append(existing_new: str, incoming_new: str, fuzzy: bool = True) -> str:
    """Concatenate two branches' additions to a shared prefix, dropping lines
    from the incoming side that are exact or near-duplicates of lines already
    kept from the existing side (same filter `write_local_memory` applies).

    ``fuzzy=False`` drops only *exact* duplicates — see `_is_record_log`.
    """
    existing_clean = existing_new.strip("\n")
    if not incoming_new.strip():
        return existing_clean + ("\n" if existing_clean else "")

    existing_lines_lower = {
        line.strip().lower() for line in existing_clean.splitlines() if line.strip()
    }
    existing_normalized = {re.sub(r"^[-*+]\s+", "", line).strip() for line in existing_lines_lower}

    kept: list[str] = []
    for line in incoming_new.splitlines():
        stripped = line.strip()
        if not stripped:
            kept.append(line)
            continue
        norm = re.sub(r"^[-*+]\s+", "", stripped).strip().lower()
        if norm in existing_normalized or stripped.lower() in existing_lines_lower:
            continue
        if fuzzy and any(_jaccard_similar(norm, existing) for existing in existing_normalized):
            continue
        kept.append(line)

    incoming_clean = "\n".join(kept).strip("\n")
    if not incoming_clean:
        return existing_clean + "\n" if existing_clean else ""
    if not existing_clean:
        return incoming_clean + "\n"
    return existing_clean + "\n\n" + incoming_clean + "\n"


def _merge_frontmatter(ours_meta: dict[str, Any], theirs_meta: dict[str, Any]) -> dict[str, Any]:
    merged = dict(ours_meta)

    ours_tags_raw = ours_meta.get("tags")
    theirs_tags_raw = theirs_meta.get("tags")
    ours_tags: list[Any] = ours_tags_raw if isinstance(ours_tags_raw, list) else []
    theirs_tags: list[Any] = theirs_tags_raw if isinstance(theirs_tags_raw, list) else []
    if ours_tags or theirs_tags:
        union: list[Any] = []
        for tag in [*ours_tags, *theirs_tags]:
            if tag not in union:
                union.append(tag)
        merged["tags"] = union

    ours_prio = str(ours_meta.get("priority") or "medium")
    theirs_prio = str(theirs_meta.get("priority") or "medium")
    if PRIORITY_ORDER.get(theirs_prio, 1) < PRIORITY_ORDER.get(ours_prio, 1):
        merged["priority"] = theirs_prio

    ours_lu = str(ours_meta.get("last_updated") or "")
    theirs_lu = str(theirs_meta.get("last_updated") or "")
    merged["last_updated"] = (
        max(ours_lu, theirs_lu) if ours_lu and theirs_lu else (ours_lu or theirs_lu)
    )

    merged["schema_version"] = CURRENT_SCHEMA_VERSION

    for key, value in theirs_meta.items():
        if key not in merged:
            merged[key] = value

    return merged


def _is_derived_view(metadata: dict[str, Any], path_hint: str | None) -> bool:
    """True for files Memory Fabric rebuilds from `memory-store/` rather than
    accepting hand-written content into: the `generated: true` root maps
    (`architecture.md`, `failures.md`, ...) and the two discovery indexes.

    `index.md` is recognized from frontmatter alone as well as from the path, so
    clones that registered the driver before it took a `%P` argument still get
    conflict-free indexes.
    """
    if metadata.get("generated"):
        return True
    if str(metadata.get("section") or "") == "index":
        return True
    if str(metadata.get("store_path") or "") == "index":
        return True
    return bool(path_hint) and Path(str(path_hint)).name == "index.md"


def _union_merge_bodies(ancestor: str, ours: str, theirs: str) -> str:
    """Three-way merge that resolves every overlap by keeping both sides.

    Delegates to `git merge-file --union`, which anchors each side's additions
    where they actually belong instead of lumping them at the end. Falls back to
    a plain union of lines when git is unavailable (the driver itself is only
    ever invoked by git, but `resolve_unmerged` and the tests are not).

    Always returns LF-only text. The temp files are written as bytes and the
    result is normalized because `Path.write_text` translates `\\n` to `\\r\\n`
    on Windows, and git faithfully returns the CRLF it was given — while
    `parse_frontmatter` normalizes line endings on the way back in. Hashing the
    un-normalized text would leave every merged map with a `body_hash` that
    cannot match its own body, which is precisely the state that makes
    `regenerate_maps` treat the merge as a hand edit and fold it into the store.
    """
    with tempfile.TemporaryDirectory() as temp:
        paths = {}
        for name, text in (("base", ancestor), ("ours", ours), ("theirs", theirs)):
            path = Path(temp) / name
            path.write_bytes(text.encode("utf-8"))
            paths[name] = str(path)
        try:
            res = subprocess.run(
                [
                    "git",
                    "merge-file",
                    "--union",
                    "-p",
                    paths["ours"],
                    paths["base"],
                    paths["theirs"],
                ],
                capture_output=True,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            res = None
        if res is not None and res.returncode == 0:
            return res.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")

    ancestor_lines = set(ancestor.splitlines())
    ours_lines = ours.splitlines()
    seen = set(ours_lines)
    merged = list(ours_lines)
    merged.extend(
        line for line in theirs.splitlines() if line not in seen and line not in ancestor_lines
    )
    return "\n".join(merged) + ("\n" if merged else "")


def _merge_derived_view(
    ancestor_body: str,
    ours_meta: dict[str, Any],
    ours_body: str,
    theirs_meta: dict[str, Any],
    theirs_body: str,
) -> str:
    """Union-merge a generated map or index and re-stamp its generation state.

    The re-stamp is not cosmetic. `regenerate_maps` decides whether a map body
    was hand-edited by comparing it against the recorded `body_hash`, and folds
    anything that fails that check into `memory-store/` for review. Leaving the
    pre-merge hash on a merged body would make the next Dreaming run mistake the
    merge for a human edit and copy the union — duplicated bullets and all —
    into the store as a permanent memory. So: record the hash of what we
    actually wrote (not hand-written, nothing to fold) and blank the
    `store_fingerprint` (stale, so the map is rebuilt from the store rather than
    skipped as unchanged).
    """
    merged_body = _union_merge_bodies(ancestor_body, ours_body, theirs_body)
    merged_meta = _merge_frontmatter(ours_meta, theirs_meta)
    if merged_meta.get("generated"):
        merged_meta["body_hash"] = _body_hash(merged_body)
        merged_meta["store_fingerprint"] = ""
    return dump_frontmatter(merged_meta, merged_body)


def _split_blocks(body: str) -> list[tuple[str, str]]:
    """Split a memory body into `(key, text)` blocks, one per `##` heading.

    Content before the first heading is the `""` block. Repeated identical
    headings get distinct keys so they stay separate units instead of collapsing
    into one another when the blocks are matched up across branches.

    Block text is stored without trailing blank lines: the blank line before the
    next heading is separation, not content, and letting it into the comparison
    would make an untouched block look edited on the branch that appended
    something after it. Blocks are rejoined with a blank line between them.
    """
    blocks: list[tuple[str, str]] = []
    seen: dict[str, int] = {}
    key = ""
    current: list[str] = []
    for line in body.splitlines(keepends=True):
        if _HEADING_RE.match(line):
            blocks.append((key, "".join(current).rstrip("\n")))
            heading = line.strip()
            occurrence = seen.get(heading, 0)
            seen[heading] = occurrence + 1
            key = heading if occurrence == 0 else f"{heading}\x00{occurrence}"
            current = [line]
        else:
            current.append(line)
    blocks.append((key, "".join(current).rstrip("\n")))
    return blocks


def _merged_block_order(
    ours_blocks: list[tuple[str, str]],
    theirs_blocks: list[tuple[str, str]],
    ancestor_keys: set[str],
) -> list[str]:
    """Ours' block order, with theirs-only blocks spliced in after whichever
    block preceded them on their branch. Blocks missing from ours that the
    ancestor had were deleted by ours, and stay deleted."""
    order = [key for key, _ in ours_blocks]
    ours_keys = {key for key, _ in ours_blocks}
    for index, (key, _) in enumerate(theirs_blocks):
        if key in ours_keys or key in ancestor_keys:
            continue
        anchor = next(
            (prev for prev, _ in reversed(theirs_blocks[:index]) if prev in order),
            None,
        )
        order.insert(order.index(anchor) + 1 if anchor is not None else 0, key)
    return order


def _merge_blocks(
    ancestor_body: str, ours_body: str, theirs_body: str, fuzzy: bool = True
) -> str | None:
    """Merge two branches block by block, so edits that touch different facts in
    the same file never collide. Returns None when a single block was rewritten
    on both sides — the one shape that genuinely needs a human."""
    ancestor = dict(_split_blocks(ancestor_body))
    ours_blocks = _split_blocks(ours_body)
    theirs_blocks = _split_blocks(theirs_body)
    ours = dict(ours_blocks)
    theirs = dict(theirs_blocks)

    merged: list[str] = []
    for key in _merged_block_order(ours_blocks, theirs_blocks, set(ancestor)):
        ours_text = ours.get(key)
        theirs_text = theirs.get(key)
        base_text = ancestor.get(key)

        if ours_text is None:
            if theirs_text:
                merged.append(theirs_text)
            continue
        if theirs_text is None:
            # Theirs deleted a block it never touched otherwise: honor the
            # delete. If ours also changed it, keep ours — dropping a fact
            # somebody just wrote is the more expensive mistake.
            if base_text is not None and ours_text == base_text:
                continue
            merged.append(ours_text)
            continue
        if ours_text == theirs_text or theirs_text == base_text:
            merged.append(ours_text)
            continue
        if ours_text == base_text:
            merged.append(theirs_text)
            continue

        base = base_text or ""
        if ours_text.startswith(base) and theirs_text.startswith(base):
            appended = _dedupe_append(ours_text[len(base) :], theirs_text[len(base) :], fuzzy=fuzzy)
            merged.append((base + appended).rstrip("\n"))
            continue
        return None

    return "\n\n".join(block for block in merged if block) + "\n"


def resolve_conflict(
    ancestor_text: str, ours_text: str, theirs_text: str, path_hint: str | None = None
) -> tuple[str | None, list[str]]:
    """Attempt a semantic 3-way merge of a Memory Fabric markdown file.

    Returns ``(merged_text, warnings)``. ``merged_text`` is ``None`` when the
    change shape isn't safely auto-mergeable — the caller should fall back to
    ``git merge-file`` in that case.
    """
    warnings: list[str] = []
    if ours_text == theirs_text:
        return ours_text, warnings

    try:
        _ancestor_meta, ancestor_body = (
            parse_frontmatter(ancestor_text) if ancestor_text.strip() else ({}, "")
        )
        ours_meta, ours_body = parse_frontmatter(ours_text)
        theirs_meta, theirs_body = parse_frontmatter(theirs_text)
    except FrontmatterError as exc:
        warnings.append(f"unparsed frontmatter on one side; deferring to textual merge: {exc}")
        return None, warnings

    for field in _IDENTITY_FIELDS:
        if field in ours_meta and field in theirs_meta and ours_meta[field] != theirs_meta[field]:
            warnings.append(f"`{field}` differs between branches; deferring to textual merge.")
            return None, warnings

    record_log = _is_record_log(path_hint)

    merged_body: str
    if ours_body == theirs_body:
        merged_body = ours_body
    elif ancestor_body == ours_body:
        merged_body = theirs_body
    elif ancestor_body == theirs_body:
        merged_body = ours_body
    elif _is_derived_view(ours_meta, path_hint) or _is_derived_view(theirs_meta, path_hint):
        # A rebuilt view, not authored content: never worth a conflict.
        return _merge_derived_view(
            ancestor_body, ours_meta, ours_body, theirs_meta, theirs_body
        ), warnings
    elif (
        not record_log
        and ancestor_body.strip()
        and ours_body.startswith(ancestor_body)
        and theirs_body.startswith(ancestor_body)
    ):
        # A real shared prefix, so everything past it is genuinely new on both
        # sides. An *empty* ancestor is not a shared prefix — every string
        # starts with "" — and falls through to the block merge below, which
        # keeps each side's records whole instead of deduping one body against
        # the other. Record logs skip this path for the same reason at every
        # ancestor (see `_RECORD_LOG_PREFIX`).
        ours_new = ours_body[len(ancestor_body) :]
        theirs_new = theirs_body[len(ancestor_body) :]
        merged_body = ancestor_body + _dedupe_append(ours_new, theirs_new)
    else:
        block_merged = _merge_blocks(ancestor_body, ours_body, theirs_body, fuzzy=not record_log)
        if block_merged is None:
            warnings.append(
                "the same block was rewritten on both sides (body changes are not pure "
                "appends); deferring to textual merge."
            )
            return None, warnings
        merged_body = block_merged

    merged_meta = _merge_frontmatter(ours_meta, theirs_meta)
    return dump_frontmatter(merged_meta, merged_body), warnings
