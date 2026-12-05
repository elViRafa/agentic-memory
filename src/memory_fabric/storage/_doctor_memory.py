"""Diagnose memory contents, steering, and generated rule drift."""

from __future__ import annotations

import contextlib
import os
import re
from pathlib import Path

from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import global_memory_dir, project_root
from memory_fabric.security import redact_secrets
from memory_fabric.storage._shared import (
    _is_ignored_local_memory_path,
    _is_steering_file,
    _iter_markdown_files,
    _path_to_store_path,
    _steering_context_enabled,
    _steering_sync_enabled,
    estimate_tokens,
)
from memory_fabric.storage.hygiene import (
    high_priority_inflation,
    is_posture_path,
    is_weak_summary,
    looks_complete_path,
    looks_resolved_text,
    steering_body_is_placeholder,
    store_priority_counts,
)
from memory_fabric.storage.sync_agents import _FABRIC_HEADING_RE
from memory_fabric.templates import (
    DIRECTIVES_BLOCK_END,
    DIRECTIVES_BLOCK_START,
    GENERATED_MAP_SECTIONS,
    INSTRUCTIONS_BLOCK_END,
    INSTRUCTIONS_BLOCK_START,
)


def _check_contradictions(memory_dir: Path, warnings: list[str]) -> None:
    """Surface store conflicts for review; never pick a winner."""
    try:
        from memory_fabric.storage.contradictions import detect_contradictions

        hits = detect_contradictions(memory_dir)
    except Exception:  # noqa: BLE001 - doctor must not fail on an advisory scan.
        return
    if not hits:
        return
    for hit in hits[:5]:
        warnings.append(f"Contradiction detected ({hit.kind}): {hit.message}")
    extra = len(hits) - 5
    if extra > 0:
        warnings.append(
            f"…and {extra} more contradiction(s). Full list: evals/contradictions.json "
            "(after Dream). Review them; Dreaming will not pick a winner."
        )


def _check_stale_only_decisions(memory_dir: Path, warnings: list[str]) -> None:
    """Warn when the decisions category is entirely stale / superseded."""
    store_root = memory_dir / "memory-store" / "decisions"
    if not store_root.is_dir():
        return
    files = [p for p in _iter_markdown_files(store_root) if p.name != "index.md"]
    if not files:
        return
    stale_n = 0
    for path in files:
        try:
            metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        status = str(metadata.get("review_status") or "").strip().lower()
        if (
            status in {"stale", "broken-evidence"}
            or str(metadata.get("superseded_by") or "").strip()
        ):
            stale_n += 1
    if stale_n and stale_n == len(files):
        warnings.append(
            f"decisions/ has {stale_n} file(s) and all are stale or superseded — "
            "the decisions map no longer reflects the live stack. Archive or "
            "replace them with current ADRs."
        )


def _check_prose_superseded(memory_dir: Path, warnings: list[str]) -> None:
    """Warn when bodies say 'superseded' without a supersedes/superseded_by field."""
    from memory_fabric.storage.close import body_claims_superseded_without_field

    store_root = memory_dir / "memory-store"
    if not store_root.is_dir():
        return
    flagged: list[str] = []
    for path in _iter_markdown_files(store_root):
        if path.name == "index.md":
            continue
        try:
            rel = path.relative_to(store_root).as_posix()
        except ValueError:
            continue
        if rel.startswith("reviews/"):
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        if body_claims_superseded_without_field(metadata, body):
            flagged.append(rel[:-3] if rel.endswith(".md") else rel)
            if len(flagged) >= 5:
                break
    if flagged:
        sample = ", ".join(f"`{p}`" for p in flagged[:3])
        extra = f" (+{len(flagged) - 3} more shown capped)" if len(flagged) > 3 else ""
        warnings.append(
            f"Prose claims supersession without a close field: {sample}{extra}. "
            "Add `supersedes: <path>` on write, or promote a review — age alone "
            "does not close a fact."
        )


def _check_off_topic_failures(memory_dir: Path, warnings: list[str]) -> None:
    """Flag failure memories with near-zero overlap against project vocabulary."""
    from memory_fabric.storage.ranking import tokenize

    store_root = memory_dir / "memory-store"
    failures = store_root / "failures"
    if not failures.is_dir():
        return
    vocab: set[str] = set()
    for rel in ("framework-rules.md", "architecture.md", "schemas.md"):
        path = memory_dir / rel
        if not path.exists():
            continue
        try:
            _meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        vocab.update(tokenize(body))
    for path in _iter_markdown_files(store_root):
        if path.name == "index.md":
            continue
        sp = str(path.relative_to(store_root)).replace("\\", "/")
        if not sp.startswith(("pretraining/", "fine-tuning/", "architecture/", "decisions/")):
            continue
        try:
            _meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        vocab.update(tokenize(body)[:80])
    if len(vocab) < 20:
        return
    flagged = 0
    for path in _iter_markdown_files(failures):
        if path.name == "index.md":
            continue
        try:
            _meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        tokens = set(tokenize(body))
        if len(tokens) < 8:
            continue
        overlap = len(tokens & vocab) / max(1, len(tokens))
        if overlap < 0.05:
            flagged += 1
            if flagged <= 3:
                rel = path.relative_to(memory_dir).as_posix()
                warnings.append(
                    f"off_topic_failure: {rel} has near-zero token overlap with "
                    "project maps — consider quarantining or deleting it."
                )
    if flagged > 3:
        warnings.append(f"…and {flagged - 3} more off-topic failure memories.")


def _check_adr_in_diary_prefix(memory_dir: Path, warnings: list[str]) -> None:
    """Advisory: decision-shaped bodies living under diary prefixes."""
    store_root = memory_dir / "memory-store"
    if not store_root.is_dir():
        return
    adr_re = re.compile(
        r"^(?:#{1,6}\s+)?(?:decision|adr)\b|\bwe (?:decided|chose)\b",
        re.IGNORECASE | re.MULTILINE,
    )
    diary_prefixes = ("pretraining/", "fine-tuning/")
    flagged = 0
    for path in _iter_markdown_files(store_root):
        if path.name == "index.md":
            continue
        sp = path.relative_to(store_root).as_posix()
        if not any(sp.startswith(p) for p in diary_prefixes):
            continue
        if "handoff" in sp or sp.endswith("-complete.md") or "/complete" in sp:
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        blob = f"{metadata.get('title', '')}\n{body}"
        if not adr_re.search(blob):
            continue
        flagged += 1
        if flagged <= 3:
            warnings.append(
                f"{sp} looks like an ADR under a diary prefix — consider "
                "copying the durable decision to decisions/ (advisory)."
            )
    if flagged > 3:
        warnings.append(f"…and {flagged - 3} more diary-prefix ADR-shaped files.")


def _check_resolved_high_priority(memory_dir: Path, warnings: list[str]) -> None:
    """Flag high-priority entries whose bodies declare themselves resolved."""
    store_root = memory_dir / "memory-store"
    if not store_root.exists():
        return
    flagged = 0
    for path in _iter_markdown_files(store_root):
        if path == store_root / "index.md" or _is_ignored_local_memory_path(memory_dir, path):
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        try:
            sp = _path_to_store_path(store_root, path)
        except ValueError:
            sp = path.stem
        role = str(metadata.get("role") or "")
        if metadata.get("generated") or is_posture_path(sp, role=role):
            continue
        if looks_complete_path(sp) and str(metadata.get("priority") or "") == "high":
            flagged += 1
            if flagged <= 5:
                warnings.append(
                    f"{path.relative_to(memory_dir)} is a `-complete` path still at "
                    "priority=high; lower it so live handoffs win retrieval."
                )
            continue
        if str(metadata.get("priority") or "") != "high":
            continue
        if looks_resolved_text(body) or looks_resolved_text(str(metadata.get("summary") or "")):
            flagged += 1
            if flagged <= 5:
                warnings.append(
                    f"{path.relative_to(memory_dir)} is priority=high but its body looks resolved; "
                    "lower the priority so it stops competing with live facts."
                )
    if flagged > 5:
        warnings.append(f"…and {flagged - 5} more high-priority entries look resolved.")


def _check_priority_inflation(memory_dir: Path, warnings: list[str]) -> None:
    store_root = memory_dir / "memory-store"
    high, total = store_priority_counts(store_root)
    if high_priority_inflation(high, total):
        pct = round(100 * high / total)
        warnings.append(
            f"{high}/{total} store files ({pct}%) are priority=high; "
            "priority no longer discriminates in retrieval. Use high only for live constraints."
        )


def _check_placeholder_steering(memory_dir: Path, warnings: list[str]) -> None:
    if not memory_dir.exists():
        return
    for path in sorted(memory_dir.glob("*.md")):
        if not _is_steering_file(path):
            continue
        try:
            _metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        if steering_body_is_placeholder(body):
            warnings.append(
                f"{path.name} is placeholder steering still in the always-on pack; "
                "fill it or agents pay for an empty file every session."
            )


def _check_weak_store_summaries(memory_dir: Path, warnings: list[str]) -> None:
    store_root = memory_dir / "memory-store"
    if not store_root.exists():
        return
    flagged = 0
    for path in _iter_markdown_files(store_root):
        if path.name == "index.md":
            continue
        try:
            metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        summary = str(metadata.get("summary") or "")
        title = str(metadata.get("title") or "")
        if is_weak_summary(summary, title):
            flagged += 1
            if flagged <= 5:
                warnings.append(
                    f"{path.relative_to(memory_dir)} has a weak summary "
                    "(timestamp, title-echo, or too short) — maps-first retrieval cannot use it."
                )
    if flagged > 5:
        warnings.append(f"…and {flagged - 5} more store files have weak summaries.")


def _check_stale_candidates(memory_dir: Path, warnings: list[str]) -> None:
    try:
        ttl_days = int(os.environ.get("MEMORY_FABRIC_CANDIDATE_TTL_DAYS", "14"))
    except (ValueError, TypeError):
        ttl_days = 14
    if ttl_days <= 0:
        return
    candidates = memory_dir / "candidates"
    if not candidates.is_dir():
        return
    import time

    cutoff = time.time() - ttl_days * 86400
    stale = 0
    try:
        for path in candidates.iterdir():
            if path.is_dir() and path.stat().st_mtime < cutoff:
                stale += 1
    except OSError:
        return
    if stale:
        warnings.append(
            f"{stale} candidate store(s) older than {ttl_days} days "
            "(MEMORY_FABRIC_CANDIDATE_TTL_DAYS). Run `ai-memory clean` to prune them."
        )


def _check_mangled_slugs(memory_dir: Path, warnings: list[str]) -> None:
    from memory_fabric.storage.ranking import slugify

    store_root = memory_dir / "memory-store"
    if not store_root.exists():
        return
    mangled = 0
    for path in _iter_markdown_files(store_root):
        if _is_ignored_local_memory_path(memory_dir, path) or path.name == "index.md":
            continue
        try:
            metadata, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue
        title = str(metadata.get("title") or "")
        if not title:
            continue
        expected = slugify(title)
        if expected and expected != path.stem and _looks_accent_mangled(title, path.stem, expected):
            mangled += 1
            if mangled <= 5:
                warnings.append(
                    f"Store slug `{path.stem}` looks accent-mangled "
                    f"(expected `{expected}` from title). "
                    "Run `ai-memory migrate --fix-slugs`."
                )
    if mangled > 5:
        warnings.append(f"…and {mangled - 5} more accent-mangled slugs.")


def _looks_accent_mangled(title: str, stem: str, expected: str) -> bool:
    import unicodedata

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", stem):
        return False
    title = unicodedata.normalize("NFC", title).lower()
    if title.isascii():
        return False
    # The old slugger replaced runs containing accented letters with a dash.
    # Also require a split inside a word, rather than a lost standalone word.
    has_split = any(
        ch.isalpha()
        and not ch.isascii()
        and (
            (i > 0 and title[i - 1].isascii() and title[i - 1].isalpha())
            or (i + 1 < len(title) and title[i + 1].isascii() and title[i + 1].isalpha())
        )
        for i, ch in enumerate(title)
    )
    old_slug = re.sub(r"[^a-z0-9]+", "-", title).strip("-")[:60].rstrip("-")
    return has_split and old_slug == stem and stem != expected


def _check_legacy_flat_sections(memory_dir: Path, warnings: list[str]) -> None:
    """Flag root map sections that are hand-written rather than generated.

    Store-first (v1.0): the map sections are generated views over
    ``memory-store/<category>/``, rebuilt by Dreaming, and no longer have a
    supported flat write path. A file at one of those names without
    ``generated: true`` frontmatter is legacy hand-written content from before
    the store-first migration — point the user at ``ai-memory migrate``, which
    splits it into the store and rewrites the flat file as a generated map.

    An *empty* legacy map (a bare scaffold, or a stub whose store category never
    received an entry) is exempt: ``migrate`` skips it by the same rule, so
    warning about it is a permanent nag with no action that clears it. The next
    Dream regenerates the file and stamps ``generated: true`` on its own.
    """
    for section in sorted(GENERATED_MAP_SECTIONS):
        path = memory_dir / f"{section}.md"
        if not path.exists():
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            continue  # unreadable files are already reported by the per-file loop
        if not metadata.get("generated") and _map_has_migratable_content(section, body):
            warnings.append(
                f"`{section}.md` is a hand-written root section, but under the store-first "
                f"model it must be a generated map over memory-store/{section}/. Run "
                "`ai-memory migrate` to split its content into the store and regenerate the map."
            )


def _map_has_migratable_content(section: str, body: str) -> bool:
    """True when `ai-memory migrate` would extract at least one entry from a map.

    Deliberately mirrors migrate's own skip rules (empty body, init starter
    placeholder, no non-empty chunk) rather than re-deciding what "has content"
    means, so doctor can never flag a file migrate refuses to act on. Imported
    lazily for the same reason the consolidation import in `init` is: keeps
    lifecycle out of the maps/migrate import chain at module load.
    """
    from memory_fabric.storage.maps import _is_starter_placeholder
    from memory_fabric.storage.migrate import _split_by_headings

    if not body.strip() or _is_starter_placeholder(section, body):
        return False
    return any(chunk.strip() for _heading, chunk in _split_by_headings(body))


_DIRECTIVE_BUDGET_DEFAULT = 3000


def _steering_files(memory_dir: Path) -> list[Path]:
    return [
        path
        for path in sorted(memory_dir.glob("*.md"))
        if not _is_ignored_local_memory_path(memory_dir, path) and _is_steering_file(path)
    ]


def _check_directive_budget(memory_dir: Path, warnings: list[str]) -> None:
    """Warn when the always-loaded context surface outgrows its budget.

    The surface is the global Tier 0 file plus every `context: true` steering
    section — all of it injected in full into every session, exempt from the
    normal token budget, so nothing else pushes back on its growth. The
    `sync: true` block is sized separately in the message: synced directives
    live in per-tool files, not in MCP context, so they don't count against
    this budget.
    """
    threshold = _DIRECTIVE_BUDGET_DEFAULT
    try:
        env_threshold = int(os.environ.get("MEMORY_FABRIC_DIRECTIVE_BUDGET", ""))
        if env_threshold > 0:
            threshold = env_threshold
    except (ValueError, TypeError):
        pass

    context_tokens = 0
    sync_tokens = 0
    tier0 = global_memory_dir() / "directives.md"
    if tier0.exists():
        # An unreadable Tier 0 file just drops out of the size estimate.
        with contextlib.suppress(OSError, UnicodeDecodeError):
            context_tokens += estimate_tokens(tier0.read_text(encoding="utf-8"))
    for path in _steering_files(memory_dir):
        try:
            tokens = estimate_tokens(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        if _steering_context_enabled(path):
            context_tokens += tokens
        if _steering_sync_enabled(path):
            sync_tokens += tokens

    if context_tokens > threshold:
        warnings.append(
            f"Always-loaded context surface is ~{context_tokens} tokens (budget: {threshold}; "
            f"override via MEMORY_FABRIC_DIRECTIVE_BUDGET). Every session pays this in full — "
            f"trim the global Tier 0 file or set `context: false` on long steering sections "
            f"(synced directives reach file-reading agents anyway; the `sync: true` block is "
            f"~{sync_tokens} tokens and costs no context)."
        )


def _check_steering_secrets(memory_dir: Path, warnings: list[str]) -> None:
    """Detect-only secret scan over hand-curated steering files.

    Hand edits bypass the write path's redaction, so doctor re-runs the same
    detector here — warning only, never rewriting the file.
    """
    for path in _steering_files(memory_dir):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        _redacted, matches = redact_secrets(text)
        if matches:
            warnings.append(
                f"{path}: {matches} potential secret(s) detected in this hand-curated steering "
                "file (hand edits bypass write-path redaction). Remove them and rotate any real "
                "credentials — doctor never rewrites files."
            )


def _check_stale_fabric_blocks(cwd: str, warnings: list[str]) -> None:
    """Flag fabric headings living outside managed marker blocks.

    Pre-v1.1 syncs wrote heading-to-EOF blocks into the shared user files with
    no markers. Exact old templates can be removed with sync-agents; edited
    sections require human review.
    """
    root = project_root(cwd)
    marker_block_res = [
        re.compile(
            re.escape(start) + r".*?" + re.escape(end),
            re.DOTALL,
        )
        for start, end in (
            (INSTRUCTIONS_BLOCK_START, INSTRUCTIONS_BLOCK_END),
            (DIRECTIVES_BLOCK_START, DIRECTIVES_BLOCK_END),
        )
    ]
    for relative in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md"):
        path = root / relative
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        outside = text
        for pattern in marker_block_res:
            outside = pattern.sub("", outside)
        if _FABRIC_HEADING_RE.search(outside):
            warnings.append(
                f"{relative} contains a Memory Fabric block outside the managed markers "
                "(possible legacy content). Run `ai-memory sync-agents --clean-legacy` "
                "for known templates, or review the section manually."
            )


def _check_ignored_agent_files(cwd: str, warnings: list[str]) -> None:
    """Flag generated agent files the host repo's .gitignore excludes.

    These files are the entire delivery mechanism: a teammate (or a CI agent,
    or Copilot on someone else's checkout) only ever sees the protocol and the
    project directives because the files are committed. A broad ignore rule —
    `AGENTS.md` swept up by a docs pattern, `.cursor/` or `.windsurf/` ignored
    as editor cruft — means `sync-agents` keeps succeeding while nothing ever
    reaches anyone else. Nothing else in the system notices, hence this check.

    Force-added files need no special handling: `git check-ignore` consults the
    index by default (that is what `--no-index` turns off), so a tracked file is
    never reported even when a pattern matches it — which is the right answer
    here, since a committed file is delivered regardless of the ignore rule.
    """
    root = project_root(cwd)
    candidates = [
        "AGENTS.md",
        "CLAUDE.md",
        ".github/copilot-instructions.md",
        ".agents/rules/memory-store.md",
        ".agents/rules/dreaming.md",
        ".agents/rules/project-directives.md",
        ".cursor/rules/memory-fabric.mdc",
        ".cursor/rules/project-directives.mdc",
        ".windsurf/rules/memory-fabric.md",
        ".windsurf/rules/project-directives.md",
    ]
    existing = [rel for rel in candidates if (root / rel).exists()]
    if not existing:
        return

    from memory_fabric.storage.capture import _git

    # Exit 1 ("nothing ignored"), a non-git directory (exit 128), and a missing
    # git binary all surface as None here — all three mean "no warning", so the
    # single call needs no branching around it.
    ignored_out = _git(str(root), "check-ignore", "--", *existing)
    undelivered = sorted(
        {line.strip() for line in (ignored_out or "").splitlines() if line.strip()}
    )
    if undelivered:
        warnings.append(
            f"Generated agent file(s) are gitignored and untracked: {', '.join(undelivered)}. "
            "They are regenerated locally but never committed, so teammates and CI agents "
            "receive neither the memory protocol nor the project directives. Remove the "
            "ignore rule (or `git add -f` these paths) to restore delivery."
        )
