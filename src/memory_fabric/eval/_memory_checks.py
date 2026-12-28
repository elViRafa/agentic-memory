"""Evaluate section, metadata, and safety checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from memory_fabric.contracts import EvalCategory, EvalCheck
from memory_fabric.eval._shared import (
    MEMORY_WEIGHTS,
    SECRETS_MARKER,
    _category,
    _check,
    _is_timezone_aware,
)
from memory_fabric.frontmatter import FrontmatterError, parse_frontmatter
from memory_fabric.paths import local_memory_dir
from memory_fabric.security import redact_secrets
from memory_fabric.storage._shared import (
    STEERING_SECTIONS,
    _is_ignored_local_memory_path,
)
from memory_fabric.storage.hygiene import (
    HIGH_PRIORITY_WARN_ABSOLUTE,
    HIGH_PRIORITY_WARN_FRACTION,
    HIGH_PRIORITY_WARN_MIN_FILES,
    is_weak_summary,
    steering_body_is_placeholder,
    store_priority_counts,
)
from memory_fabric.storage.maps import category_fingerprint
from memory_fabric.storage.verify import verify_evidence


def _evaluate_section_coverage(
    memory_dir: Path, sections: dict[str, dict[str, Any]]
) -> EvalCategory:
    """Store-first coverage: granular memories exist, root maps are generated and fresh.

    Replaces the legacy flat-file presence scoring: `memory-store/` is the source
    of truth, root maps are generated views over it, and a stale generated map is
    a failing check (the fingerprint no longer matches the store category).
    """
    checks: list[EvalCheck] = []
    store_root = memory_dir / "memory-store"
    store_entries = (
        [
            path
            for path in store_root.rglob("*.md")
            if path.is_file()
            and path.name != "index.md"
            and not _is_ignored_local_memory_path(memory_dir, path)
        ]
        if store_root.exists()
        else []
    )

    if not store_entries:
        checks.append(
            _check(
                "memory_store_empty",
                "fail",
                "high",
                "memory-store/ holds no granular memories.",
                "Write facts with write_memory_store_tool — the store is the "
                "source of truth in the store-first model.",
            )
        )
    else:
        checks.append(
            _check(
                "memory_store_present",
                "pass",
                "info",
                f"memory-store/ holds {len(store_entries)} granular memories.",
                "Keep writing one fact per file with write_memory_store_tool.",
            )
        )
        loose = [p for p in store_entries if p.parent == store_root]
        if loose:
            checks.append(
                _check(
                    "store_uncategorized",
                    "warn",
                    "low",
                    f"{len(loose)} store file(s) sit at the store root instead of a category subdirectory.",
                    "Use categorized store paths like `architecture/<topic>` so maps can be generated per category.",
                )
            )

        categories = sorted(
            {
                p.relative_to(store_root).parts[0]
                for p in store_entries
                if len(p.relative_to(store_root).parts) > 1
            }
        )
        for category in categories:
            if category in STEERING_SECTIONS:
                continue
            map_path = memory_dir / f"{category}.md"
            if not map_path.exists():
                checks.append(
                    _check(
                        f"{category}_map_missing",
                        "warn",
                        "medium",
                        f"No generated map for memory-store/{category}/.",
                        "Run Dreaming to generate root maps from the store.",
                        "ai-memory dream --apply",
                    )
                )
                continue
            try:
                metadata, _body = parse_frontmatter(map_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
                checks.append(
                    _check(
                        f"{category}_map_unreadable",
                        "fail",
                        "high",
                        f"{category}.md cannot be parsed: {exc}",
                        "Fix the file so it is valid UTF-8 Markdown with frontmatter.",
                    )
                )
                continue
            if not metadata.get("generated"):
                checks.append(
                    _check(
                        f"{category}_map_handwritten",
                        "warn",
                        "medium",
                        f"{category}.md is a legacy hand-written map; the store-first model expects generated maps.",
                        "Run Dreaming: hand-written content is folded into the store for review and the map is regenerated.",
                        "ai-memory dream --apply",
                    )
                )
                continue
            if str(metadata.get("store_fingerprint") or "") != category_fingerprint(
                store_root, category
            ):
                checks.append(
                    _check(
                        f"{category}_map_stale",
                        "fail",
                        "medium",
                        f"Generated map {category}.md is stale: memory-store/{category}/ changed after it was generated.",
                        "Run Dreaming to regenerate the map from the store.",
                        "ai-memory dream --apply",
                    )
                )
            else:
                checks.append(
                    _check(
                        f"{category}_map_fresh",
                        "pass",
                        "info",
                        f"{category}.md is a fresh generated view of memory-store/{category}/.",
                        "Nothing to do.",
                    )
                )

    for steering in sorted(STEERING_SECTIONS):
        if (memory_dir / f"{steering}.md").exists():
            checks.append(
                _check(
                    f"{steering}_present",
                    "pass",
                    "info",
                    f"Steering section {steering}.md exists (always loaded into context).",
                    "Keep it short and universally applicable.",
                )
            )
        else:
            checks.append(
                _check(
                    f"{steering}_missing",
                    "warn",
                    "low",
                    f"Steering section {steering}.md is missing.",
                    "Create it with ai-memory init, or with write_local_memory_tool "
                    f"if the project needs {steering} directives.",
                )
            )
    return _category("section_coverage", MEMORY_WEIGHTS["section_coverage"], checks)


def _evaluate_metadata_quality(
    cwd: str,
    sections: dict[str, dict[str, Any]],
    memory_dir: Path | None = None,
    *,
    strict_priority_count: bool = False,
) -> EvalCategory:
    checks: list[EvalCheck] = []

    # Self-verifying citations: read-only here (eval must not mutate files as a
    # side effect of scoring) — `ai-memory verify --apply` is the explicit, opt-in
    # action that stamps review_status: broken-evidence. `memory_dir` lets a
    # snapshot-scoring caller check that snapshot's evidence lists instead of
    # the live store's.
    verify_result = verify_evidence(cwd, mark_broken=False, memory_dir=memory_dir)
    for broken in verify_result["broken"]:
        checks.append(
            _check(
                f"{broken['key']}_evidence_broken",
                "fail",
                "high",
                f"{broken['key']} cites evidence that no longer resolves: "
                + "; ".join(broken["problems"]),
                "Run `ai-memory verify` and update or remove the stale citation.",
                "ai-memory verify",
            )
        )
    if verify_result["stale_lines"]:
        checks.append(
            _check(
                "evidence_stale_lines",
                "warn",
                "low",
                f"{len(verify_result['stale_lines'])} memory file(s) cite lines past EOF.",
                "Run 'ai-memory verify --check' to find line numbers to update.",
            )
        )
    counts = verify_result["coverage"]
    if counts["skipped"]:
        checks.append(
            _check(
                "evidence_skipped",
                "warn",
                "low",
                f"{counts['skipped']} reference(s) skipped.",
                "Run ai-memory verify to review unsupported references and repository aliases.",
            )
        )
    if counts["untested"] or verify_result["unreadable_files"]:
        checks.append(
            _check(
                "evidence_untested",
                "warn",
                "low",
                f"{counts['untested']} reference(s) untested, "
                f"{verify_result['unreadable_files']} file(s) unreadable.",
                "Review verification warnings and retry.",
            )
        )
    elif counts["resolved"] and not (
        counts["broken"] or counts["skipped"] or verify_result["stale_lines"]
    ):
        checks.append(
            _check(
                "evidence_all_resolved",
                "pass",
                "info",
                f"Checked {verify_result['checked_files']} memory file(s) without broken evidence.",
                "Keep citing concrete files/commits so memory stays checkable.",
            )
        )

    for section, info in sections.items():
        if info.get("error"):
            checks.append(
                _check(
                    f"{section}_frontmatter_invalid",
                    "fail",
                    "high",
                    f"{section}.md has invalid frontmatter: {info['error']}",
                    "Restore valid YAML frontmatter with required fields.",
                )
            )
            continue
        metadata = info["metadata"]
        # Store files are identified by `store_path` (the only identity field
        # write_memory_store produces); flat sections by `section`. Requiring
        # `section` on store files flagged every entry the canonical write
        # path creates — the same local-vs-store split doctor already handles.
        identity = "store_path" if info.get("is_store") else "section"
        for field in [identity, "summary", "priority", "tags", "schema_version", "last_updated"]:
            if field not in metadata:
                checks.append(
                    _check(
                        f"{section}_{field}_missing",
                        "fail",
                        "high",
                        f"{section}.md is missing `{field}`.",
                        f"Add `{field}` to the frontmatter.",
                    )
                )
        if metadata.get("priority") not in {"high", "medium", "low"}:
            checks.append(
                _check(
                    f"{section}_priority_invalid",
                    "fail",
                    "medium",
                    f"{section}.md has invalid priority `{metadata.get('priority')}`.",
                    "Use priority high, medium, or low.",
                )
            )
        if not isinstance(metadata.get("tags"), list) or not metadata.get("tags"):
            checks.append(
                _check(
                    f"{section}_tags_weak",
                    "warn",
                    "medium",
                    f"{section}.md has missing or empty tags.",
                    "Add concise searchable tags.",
                )
            )
        if not _is_timezone_aware(str(metadata.get("last_updated", ""))):
            checks.append(
                _check(
                    f"{section}_timestamp_naive",
                    "warn",
                    "medium",
                    f"{section}.md last_updated is not timezone-aware.",
                    "Use an ISO 8601 timestamp with timezone offset.",
                )
            )
        else:
            checks.append(
                _check(
                    f"{section}_metadata_valid",
                    "pass",
                    "info",
                    f"{section}.md has usable metadata.",
                    "Keep metadata current when content changes.",
                )
            )
        if info.get("is_store") and is_weak_summary(
            str(metadata.get("summary") or ""), str(metadata.get("title") or "")
        ):
            checks.append(
                _check(
                    f"{section}_summary_weak",
                    "warn",
                    "medium",
                    f"{section} has a weak summary (timestamp, title-echo, or too short).",
                    "Write a one-line summary that says what the file decides, not when it was edited.",
                )
            )

    high, total = store_priority_counts((memory_dir or local_memory_dir(cwd)) / "memory-store")
    ratio = total >= HIGH_PRIORITY_WARN_MIN_FILES and high / total >= HIGH_PRIORITY_WARN_FRACTION
    if ratio or high >= HIGH_PRIORITY_WARN_ABSOLUTE:
        blocking = ratio or strict_priority_count
        threshold = (
            f"share >= {HIGH_PRIORITY_WARN_FRACTION:.0%}"
            if ratio
            else f"count >= {HIGH_PRIORITY_WARN_ABSOLUTE}"
        )
        checks.append(
            _check(
                "priority_inflation",
                "fail" if blocking else "warn",
                "high" if blocking else "low",
                f"{high}/{total} store files are priority=high ({threshold}).",
                "Keep high for live constraints and demote historical handoffs.",
            )
        )

    for steering in ("framework-rules", "ubiquitous-language"):
        steering_section = sections.get(steering)
        if (
            steering_section
            and not steering_section.get("error")
            and steering_body_is_placeholder(str(steering_section.get("body") or ""))
        ):
            checks.append(
                _check(
                    f"{steering}_placeholder_always_on",
                    "warn",
                    "medium",
                    f"{steering}.md is placeholder text but still occupies the always-on pack.",
                    f"Fill {steering}.md with project terms, or leave it empty so doctor can skip it.",
                )
            )

    if not checks:
        checks.append(
            _check(
                "metadata_missing",
                "fail",
                "high",
                "No metadata could be evaluated.",
                "Run ai-memory init and add valid memory files.",
            )
        )
    category = _category("metadata_quality", MEMORY_WEIGHTS["metadata_quality"], checks)
    category["evidence_counts"] = counts
    return category


def _evaluate_safety_privacy(memory_dir: Path, sections: dict[str, dict[str, Any]]) -> EvalCategory:
    checks: list[EvalCheck] = []
    gitignore = memory_dir / ".gitignore"
    if gitignore.exists():
        ignored = gitignore.read_text(encoding="utf-8", errors="replace").splitlines()
        for pattern in ["private/", "snapshots/", "candidates/", "*.log", "*.patch", "evals/"]:
            checks.append(
                _check(
                    "gitignore_" + pattern.replace("*", "star").replace("/", ""),
                    "pass" if pattern in ignored else "warn",
                    "info" if pattern in ignored else "medium",
                    f".ai-memory/.gitignore {'includes' if pattern in ignored else 'is missing'} `{pattern}`.",
                    f"Add `{pattern}` to .ai-memory/.gitignore."
                    if pattern not in ignored
                    else "No action needed.",
                )
            )
    else:
        checks.append(
            _check(
                "gitignore_missing",
                "fail",
                "high",
                ".ai-memory/.gitignore is missing.",
                "Run ai-memory init or recreate the ignore file.",
            )
        )

    for section, info in sections.items():
        if info.get("error"):
            continue
        text = str(info["raw"])
        redacted, redactions = redact_secrets(text)
        if redactions:
            checks.append(
                _check(
                    f"{section}_secret_like_content",
                    "fail",
                    "high",
                    f"{section}.md contains likely secret material.",
                    "Manually remove or rotate secrets; eval does not rewrite existing memories.",
                )
            )
        elif SECRETS_MARKER in redacted:
            checks.append(
                _check(
                    f"{section}_redacted_marker",
                    "warn",
                    "medium",
                    f"{section}.md contains redacted secret markers.",
                    "Review whether the surrounding memory should be rewritten more cleanly.",
                )
            )
        else:
            checks.append(
                _check(
                    f"{section}_secret_scan_clean",
                    "pass",
                    "info",
                    f"{section}.md has no obvious secret pattern.",
                    "Continue avoiding credentials in memory files.",
                )
            )
    return _category("safety_privacy", MEMORY_WEIGHTS["safety_privacy"], checks)
