"""Shared internals that `dream()`, `prepare_dream_payload()`, and
`apply_dream_results()` all funnel through: LLM readiness/response parsing,
git context gathering, and finalizing a candidate store's consolidation result.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from memory_fabric.contracts import DreamConsolidation, DreamResult
from memory_fabric.frontmatter import FrontmatterError, dump_frontmatter, parse_frontmatter
from memory_fabric.llm import call_llm
from memory_fabric.security import redact_secrets
from memory_fabric.storage._dream_inputs import _get_git_diff as _get_git_diff
from memory_fabric.storage._dream_inputs import _is_llm_ready as _is_llm_ready
from memory_fabric.storage._dream_inputs import _parse_llm_json_response as _parse_llm_json_response
from memory_fabric.storage._dream_inputs import _summarize_diff as _summarize_diff
from memory_fabric.storage._dream_inputs import (
    build_consolidation_prompt as build_consolidation_prompt,
)
from memory_fabric.storage._dream_lifecycle import _update_candidate_lifecycle
from memory_fabric.storage._shared import (
    SECTION_PATTERN,
    _get_section_key,
    _is_generated_file,
    _is_ignored_local_memory_path,
    _iter_markdown_files,
    _validate_store_path,
)
from memory_fabric.storage._shared import _should_skip_diff_path as _should_skip_diff_path
from memory_fabric.storage.consolidation import (
    _apply_candidate_to_live,
    _build_rewrite_tasks,
    _diff_memory_roots,
    _is_view_only_delta,
    _regenerate_index_root,
)
from memory_fabric.storage.contradictions import (
    detect_contradictions,
    pack_contradiction_messages,
    write_contradiction_report,
)
from memory_fabric.storage.maps import regenerate_maps
from memory_fabric.templates import build_empty_section, now_iso

_LAST_DREAM_APPLY = "last_dream_apply"


def _store_fingerprint(memory_dir: Path) -> str:
    """Stable hash of granular store bodies (excludes generated indexes)."""
    import hashlib

    digest = hashlib.md5()
    store = memory_dir / "memory-store"
    if not store.is_dir():
        return digest.hexdigest()
    for path in sorted(_iter_markdown_files(store)):
        if path.name == "index.md" or _is_generated_file(path):
            continue
        try:
            rel = path.relative_to(store).as_posix()
            digest.update(rel.encode("utf-8"))
            digest.update(path.read_bytes())
        except OSError:
            continue
    return digest.hexdigest()


def _mark_dream_apply(memory_dir: Path) -> None:
    private = memory_dir / "private"
    try:
        private.mkdir(parents=True, exist_ok=True)
        stamp = now_iso()
        fingerprint = _store_fingerprint(memory_dir)
        (private / _LAST_DREAM_APPLY).write_text(f"{stamp}\n{fingerprint}\n", encoding="utf-8")
    except OSError:
        return


def _discard_noop_artifacts(memory_dir: Path, snapshot: str | None, candidate_root: Path) -> None:
    """Remove the snapshot + candidate created for a dream that did not apply."""
    import shutil

    if snapshot:
        snap_dir = memory_dir / "snapshots" / snapshot
        if snap_dir.is_dir():
            shutil.rmtree(snap_dir, ignore_errors=True)
    if candidate_root.is_dir():
        shutil.rmtree(candidate_root, ignore_errors=True)


def _pack_surface_unchanged(memory_dir: Path, candidate_root: Path) -> bool:
    """True when index pack contradictions match live (ignore last_updated)."""
    volatile = ("last_updated", "consolidation_hash", "summary_hash")
    for rel in ("index.md", "memory-store/index.md"):
        live = memory_dir / rel
        cand = candidate_root / rel
        if live.exists() != cand.exists():
            return False
        if not live.exists():
            continue
        try:
            live_meta, live_body = parse_frontmatter(live.read_text(encoding="utf-8"))
            cand_meta, cand_body = parse_frontmatter(cand.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError):
            return False
        live_cmp = {k: v for k, v in live_meta.items() if k not in volatile}
        cand_cmp = {k: v for k, v in cand_meta.items() if k not in volatile}
        if live_cmp != cand_cmp or live_body.strip("\n") != cand_body.strip("\n"):
            return False
    return True


async def _process_and_finalize_candidate(
    cwd: str,
    candidate_root: Path,
    memory_dir: Path,
    resp_data: dict[str, Any],
    mode: str,
    apply: bool,
    llm_rewrite: bool,
    max_rewrite_tasks: int,
    git_diff_text: str,
    session_text: str,
    tool_calls_text: str,
    snapshot: str,
    context: Any = None,
    fallback_duplicates: int = 0,
    fallback_lines_removed: int = 0,
    fallback_files_touched: list[str] | None = None,
    is_fallback: bool = False,
) -> DreamResult:
    warnings: list[str] = []
    duplicates_found = fallback_duplicates
    lines_removed = fallback_lines_removed
    files_touched = list(fallback_files_touched) if fallback_files_touched else []

    consolidated_files = resp_data.get("consolidated_files", {})
    summaries = resp_data.get("summaries", {})

    for key, new_body in consolidated_files.items():
        if key.startswith("store/"):
            store_path = key[len("store/") :]
            try:
                _validate_store_path(store_path)
            except ValueError as exc:
                warnings.append(
                    f"Consolidation skipped store path with invalid format: {key}. Error: {exc}"
                )
                continue

            segments = store_path.strip("/").split("/")
            filename = segments[-1] + ".md"
            dir_segments = segments[:-1]
            target_dir = candidate_root / "memory-store"
            for seg in dir_segments:
                target_dir = target_dir / seg
            sec_path = target_dir / filename
        else:
            sec_name = key[len("local/") :] if key.startswith("local/") else key
            if not SECTION_PATTERN.match(sec_name):
                warnings.append(f"Consolidation skipped section with invalid name: {key}")
                continue
            sec_path = candidate_root / f"{sec_name}.md"

        if sec_path.exists():
            metadata, old_body = parse_frontmatter(sec_path.read_text(encoding="utf-8"))
        else:
            if key.startswith("store/"):
                metadata = {
                    "store_path": store_path,
                    "title": segments[-1].replace("-", " ").title(),
                    "summary": f"Memory store section for {store_path}.",
                    "priority": "medium",
                    "tags": [],
                    "schema_version": 1.3,
                    "last_updated": now_iso(),
                }
                old_body = ""
            else:
                metadata, old_body = parse_frontmatter(build_empty_section(sec_name))

        proposed_summary = summaries.get(key) or summaries.get(
            key.replace("local/", "").replace("store/", "")
        )
        if proposed_summary and len(proposed_summary) > 5:
            metadata["summary"] = proposed_summary.strip().strip("\"'")
            import hashlib

            metadata["summary_hash"] = hashlib.md5(new_body.strip().encode("utf-8")).hexdigest()

        if old_body.strip() != new_body.strip():
            rel_path = str(sec_path.relative_to(candidate_root)).replace("\\", "/")
            files_touched.append(rel_path)
            duplicates_found += 1
            lines_removed += max(0, len(old_body.splitlines()) - len(new_body.splitlines()))

            sec_path.parent.mkdir(parents=True, exist_ok=True)
            # Dream paraphrases must not launder obsolete text into looking
            # fresh: keep last_updated and review_status as they were.
            sec_path.write_text(dump_frontmatter(metadata, new_body), encoding="utf-8")

    llm_contradictions = list(resp_data.get("contradictions", []) or [])
    dream_warnings = resp_data.get("warnings", [])

    for c in llm_contradictions:
        warnings.append(f"Contradiction detected: {c}")
    for w in dream_warnings:
        warnings.append(f"Consolidation warning: {w}")

    # Deterministic contradiction net (P-10 / R7-3): small local models
    # routinely return an empty `contradictions` list even for planted
    # conflicts, and that failure is silent. Independently of what (or
    # whether) an LLM answered, flag numeric clashes, polarity reversals,
    # and named decision rollbacks. Advisory only — never pick a winner.
    # Pack surface is top-N only; full list goes to evals/contradictions.json
    # so startup context is not poisoned by polarity spam.
    det_hits = detect_contradictions(candidate_root)
    write_contradiction_report(candidate_root, det_hits, llm_contradictions)
    # evals/ is gitignored and excluded from candidate apply — also write to
    # the live tree so doctor/eval can read the full advisory list.
    write_contradiction_report(memory_dir, det_hits, llm_contradictions)
    for hit in det_hits[:5]:
        warnings.append(f"Contradiction detected ({hit.kind}): {hit.message}")
    if len(det_hits) > 5:
        warnings.append(
            f"…and {len(det_hits) - 5} more contradiction(s); see evals/contradictions.json"
        )
    _pack_messages, contradiction_count = pack_contradiction_messages(det_hits, llm_contradictions)
    # Index surface shows open review count — not truncated polarity spam.
    # Full advisory list stays in evals/contradictions.json.
    dream_contradictions: list[str] = []
    migrated_reviews: list[str] = []
    try:
        from memory_fabric.storage.review import (
            count_pending_proposals,
            migrate_legacy_reviews,
            queue_contradiction_reviews,
            queue_prose_superseded_reviews,
        )

        queued = []
        prose_queued = []
        if apply:
            migrated_reviews, migration_warnings = migrate_legacy_reviews(cwd)
            warnings.extend(migration_warnings)
            queued = queue_contradiction_reviews(cwd, det_hits)
            prose_queued = queue_prose_superseded_reviews(cwd)
        if migrated_reviews:
            warnings.append(f"Retired {len(migrated_reviews)} legacy review file(s).")
        if queued:
            warnings.append(
                f"Queued {len(queued)} contradiction review(s); "
                "promote_review writes superseded_by."
            )
        if prose_queued:
            warnings.append(
                f"Queued {len(prose_queued)} prose-superseded review(s); "
                "promote after naming the successor."
            )
        pending_n = count_pending_proposals(cwd)
        if pending_n:
            dream_contradictions = [
                f"{pending_n} contradiction/prose review(s) pending; "
                "promote_review writes superseded_by. "
                f"Full detector list: evals/contradictions.json ({contradiction_count} hit(s))."
            ]
            warnings.append(f"{pending_n} review proposal(s) pending. Run ai-memory review.")
        elif contradiction_count:
            dream_contradictions = [
                f"{contradiction_count} contradiction hit(s) recorded in "
                "evals/contradictions.json; no open reviews."
            ]
    except Exception as exc:  # noqa: BLE001 - review queue must not fail a dream.
        warnings.append(f"Contradiction review queue skipped: {exc}")
        dream_contradictions = _pack_messages

    # Recalculate hash of consolidated candidates (generated maps excluded — they
    # are derived from the store, which is already part of the hash input)
    final_sections_data = {}
    for path in _iter_markdown_files(candidate_root):
        if path.name == "index.md" or _is_ignored_local_memory_path(candidate_root, path):
            continue
        if _is_generated_file(path):
            continue
        try:
            metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, FrontmatterError) as exc:
            warnings.append(
                f"Skipped {path.relative_to(candidate_root)} during consolidation: {exc}"
            )
            continue
        key = _get_section_key(candidate_root, path)
        final_sections_data[key] = body

    import hashlib

    hash_input = []
    for name in sorted(final_sections_data.keys()):
        hash_input.append(f"section:{name}")
        hash_input.append(final_sections_data[name])
    hash_input.append(f"git_diff:{git_diff_text or ''}")
    hash_input.append(f"session:{session_text or ''}")
    hash_input.append(f"tool_calls:{tool_calls_text or ''}")

    if is_fallback:
        current_consolidation_hash = None
    else:
        current_consolidation_hash = hashlib.md5("\n".join(hash_input).encode("utf-8")).hexdigest()

    llm_active = _is_llm_ready(context)
    if llm_active:
        for path in _iter_markdown_files(candidate_root):
            if path.name == "index.md" or _is_ignored_local_memory_path(candidate_root, path):
                continue
            if _is_generated_file(path):
                continue  # maps set their own summary at generation time
            try:
                metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"))
                key = _get_section_key(candidate_root, path)

                body_hash = hashlib.md5(body.strip().encode("utf-8")).hexdigest()
                current_hash = metadata.get("summary_hash")
                current_summary = metadata.get("summary")

                is_store = key.startswith("store/")
                store_path = key[len("store/") :] if is_store else ""
                sec_name = key[len("local/") :] if key.startswith("local/") else key

                has_custom_summary = current_summary and current_summary not in {
                    "Map of available project memory sections.",
                    "Project architecture, boundaries, and important system flows.",
                    "Important data models, schemas, and contracts.",
                    "Architecture and product decisions with rationale.",
                    "Known technical debt, risks, and cleanup targets.",
                    "Project-specific vocabulary and domain terms.",
                    "Framework-specific conventions and constraints.",
                    f"Project memory section for {sec_name}.",
                    f"Memory store section for {store_path}.",
                }

                if has_custom_summary and current_hash == body_hash:
                    continue

                sum_prompt = (
                    f"Generate a concise, 1-sentence summary of the following project memory section named `{key}`. "
                    "The summary must be informative, help coding assistants decide when to read this file, and be under 150 characters. "
                    "Output ONLY the summary text, no quotes or intro:\n\n"
                    f"{body}"
                )
                new_summary = await call_llm(
                    sum_prompt, "You are a concise summarizer of software documentation.", context
                )
                new_summary_clean = new_summary.strip().strip("\"'")
                if new_summary_clean and len(new_summary_clean) > 5:
                    metadata["summary"] = new_summary_clean
                    metadata["summary_hash"] = body_hash
                    # Summary rewrite is not a truth event — keep last_updated
                    # and review_status unchanged.
                    path.write_text(dump_frontmatter(metadata, body), encoding="utf-8")
            except Exception as exc:  # noqa: BLE001 - reported via warnings, not swallowed.
                warnings.append(f"Failed to generate summary for `{path.name}`: {exc}")

    _update_candidate_lifecycle(candidate_root, warnings)

    # Store-first model: rebuild root maps as generated views over memory-store/.
    # Runs in the candidate root (changes flow through the normal diff/apply) and
    # before secret scanning so folded hand-written content is scanned too.
    maps_result = regenerate_maps(candidate_root)
    warnings.extend(maps_result["warnings"])

    # Secret scanning on inputs and candidate files
    redactions = 0
    if git_diff_text:
        _, r_count = redact_secrets(git_diff_text)
        redactions += r_count
    if session_text:
        _, r_count = redact_secrets(session_text)
        redactions += r_count
    if tool_calls_text:
        _, r_count = redact_secrets(tool_calls_text)
        redactions += r_count

    for path in _iter_markdown_files(candidate_root):
        try:
            text = path.read_text(encoding="utf-8")
            redacted, r_count = redact_secrets(text)
            if r_count > 0:
                path.write_text(redacted, encoding="utf-8")
                redactions += r_count
        except (OSError, UnicodeDecodeError) as exc:
            # Security-relevant: a file that fails the redaction pass keeps
            # whatever secrets it had, so this must not be silent.
            warnings.append(f"Secret-redaction scan skipped {path.name}: {exc}")

    if redactions > 0:
        warnings.append(f"Detected and redacted {redactions} secrets during Dreaming.")

    # Now regenerate the index file in the candidate store
    checked_files = _regenerate_index_root(
        candidate_root,
        mode=mode,
        consolidation_hash=current_consolidation_hash,
        contradictions=dream_contradictions,
        contradiction_count=contradiction_count,
        warnings=dream_warnings,
    )

    patch_preview, affected_files = _diff_memory_roots(memory_dir, candidate_root)
    rewrite_tasks = _build_rewrite_tasks(candidate_root, max_rewrite_tasks=max_rewrite_tasks)

    if not apply:
        warnings.append(
            "Dreaming generated a non-destructive candidate store; apply changes explicitly to update live memory."
        )
    if llm_rewrite:
        provider = os.environ.get("MEMORY_FABRIC_LLM_PROVIDER")
        task_count = len(rewrite_tasks)
        if not provider:
            warnings.append(
                "No LLM provider configured; generated local rewrite tasks for an external agent instead."
            )
        elif task_count:
            # P-09: the old single-sentence warning claimed no provider adapter
            # was called at all, even though the consolidation step above DID
            # call the provider directly — only the rewrite tasks are
            # agent-assisted. Say exactly which step used what.
            consolidation_note = (
                f"Consolidation called provider `{provider}` directly. "
                if not is_fallback
                else f"Provider `{provider}` is configured but consolidation used the local fallback. "
            )
            warnings.append(
                consolidation_note
                + f"The {task_count} rewrite_tasks in this result are agent-assisted: returned as "
                "instructions for the calling agent, not executed via the provider."
            )
    elif not os.environ.get("MEMORY_FABRIC_LLM_PROVIDER"):
        warnings.append("No LLM provider configured; ran local maintenance only.")

    changed = bool(migrated_reviews)

    # Check if consolidated_memory.md actually changed
    source_compiled = candidate_root / "consolidated_memory.md"
    target_compiled = memory_dir / "consolidated_memory.md"
    compiled_changed = False
    if source_compiled.exists():
        if not target_compiled.exists():
            compiled_changed = True
        else:
            try:
                if source_compiled.read_text(encoding="utf-8") != target_compiled.read_text(
                    encoding="utf-8"
                ):
                    compiled_changed = True
            except (OSError, UnicodeDecodeError) as exc:
                # Fail toward re-applying rather than silently keeping a stale
                # compiled view; still worth a trace since it's unexpected.
                warnings.append(f"Could not compare consolidated_memory.md: {exc}")
                compiled_changed = True

    # Meaningful store/map/index updates still apply. A follow-up dream that
    # only rewrites volatile timestamps leaves affected_files empty (see
    # _write_markdown_if_changed) and becomes a no-op below.
    if apply and (affected_files or compiled_changed):
        if _is_view_only_delta(
            affected_files, compiled_changed=compiled_changed, candidate_root=candidate_root
        ) and _pack_surface_unchanged(memory_dir, candidate_root):
            warnings.append(
                "Dream no-op: only generated indexes / pack surface changed; skipped apply."
            )
        else:
            _apply_candidate_to_live(memory_dir, candidate_root, affected_files)
            changed = True
            _mark_dream_apply(memory_dir)

    if migrated_reviews:
        affected_files = sorted(set(affected_files).union(migrated_reviews))
        _mark_dream_apply(memory_dir)

    if apply:
        # Retention (P-11): every dream leaves one snapshot + one candidate
        # copy of the whole memory tree behind; keep only the newest few.
        # Best-effort — an applied dream must never fail over cleanup.
        try:
            from memory_fabric.storage.snapshots import prune_dream_artifacts

            if changed:
                # After a successful apply the candidate is leftover work —
                # drop all candidates (keep_candidates=0) and keep the snapshot.
                prune_dream_artifacts(
                    cwd="",
                    keep_candidates=0,
                    protect={snapshot or ""},
                    memory_dir=memory_dir,
                )
            else:
                _discard_noop_artifacts(memory_dir, snapshot, candidate_root)
                # No live memory delta — don't report candidate-only churn
                # (e.g. volatile last_updated on indexes) as affected_files.
                affected_files = []
                patch_preview = ""
                warnings.append(
                    "Dream produced no live memory changes; discarded snapshot and candidate."
                )
        except Exception as exc:  # noqa: BLE001 - cleanup is genuinely best-effort; reported, never fatal.
            warnings.append(f"Snapshot/candidate retention cleanup failed (non-fatal): {exc}")

    consolidation: DreamConsolidation = {
        "duplicates_found": duplicates_found,
        "lines_removed": lines_removed,
        "files_touched": sorted(files_touched),
    }

    return {
        "changed": changed,
        "snapshot": snapshot,
        "warnings": warnings,
        "checked_files": checked_files,
        "candidate_store": str(candidate_root),
        "patch_preview": patch_preview,
        "affected_files": affected_files,
        "consolidation": consolidation,
        "rewrite_tasks": rewrite_tasks if llm_rewrite else [],
        "apply_required": not apply,
        "redactions": redactions,
    }
