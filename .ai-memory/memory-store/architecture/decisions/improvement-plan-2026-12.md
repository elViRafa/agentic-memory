---
store_path: architecture/decisions/improvement-plan-2026-12
title: "Phased Improvement Plan (2026-12-04)"
summary: "Prioritized implementation sequence derived from the 5-project empirical audit (`docs/improvement-plan-2026-12.md`):"
priority: medium
tags: [roadmap, decisions, retrieval, verify, security, hooks]
schema_version: 1.3
last_updated: "2026-12-05T14:48:30-03:00"
valid_from: "2026-12-04T08:40:01-03:00"
evidence: [docs/improvement-plan-2026-12.md, "docs/remediation-plan-2026-12.md:49"]
---

# Phased Improvement Plan (2026-12-04)

Prioritized implementation sequence derived from the 5-project empirical audit (`docs/improvement-plan-2026-12.md`):

- **Phase 0 — Git & Venv Reconciliation (`P0.0`)**: Reconcile local `main` (`917e80a`) with `origin/main` (`cc9c73e`, `v1.5.0`), preserve `docs/*2026-12*.md`, remove temp worktree `mf150-5910d560`, and install editable `.[mcp,test]` into `.venv`.
- **Phase 1 (P0, `v1.5.1`) — Stop Active Harm**:
  1. Fix `_cap_section_text` infinite loop (`storage/context.py`).
  2. Exclude `/` and file-extension paths from `_HIGH_ENTROPY_PATTERN` (`security.py`).
  3. Teach `verify_evidence` internal `store_ref`, URI schemes (`hf://`, etc.), `~/`, and advisory `stale-line` vs `broken-evidence`, plus safe `--check` read-only default (`storage/verify.py`, `_evidence.py`, `cli.py`).
  4. Enforce `MEMORY_FABRIC_DIARY=0` in `tests/conftest.py` and `bench.py`, plus `diary prune-ephemeral`.
- **Phase 2 (P1, `v1.6.0`) — High-Signal Startup & Fast Recall**:
  1. Drop `store/index` from `_collect_startup_maps` when category maps exist, replace head-of-line `break` with `continue` in `_pack_sections`, and strip internal MD5 hashes from prompt fragments.
  2. Cache semantic embeddings by `(path, model, content_hash)` in `.ai-memory/private/index.db` and optimize `_sentence_search_probe` (`< 200 ms` on 576 notes).
  3. Update startup instructions for task-aware Turn-1 queries and boost `failures/` / `decisions/` matching `files_open` in `retrieve.py`.
- **Phase 3 (P2, `v1.6.x`) — Fleet Hygiene & Windows Hooks**:
  - Auto-run `sync-agents` on `init` (non-destructively patching existing `AGENTS.md`), add cross-platform `hook-run` for Cursor hooks, add `upgrade-workspace` / `doctor --fix`, move reviews out of `memory-store/reviews/` to `.ai-memory/evals/reviews.json`, fix `doctor` false positives, auto-supersede `handoff` notes, and roll out to all 4 downstream repos.
- **Phase 4 (P3, `v1.7+`) — Strategic UX**:
  - `ai-memory bootstrap` for cold-start steering, linked sister repos (`related_repos` in `.ai-memory/config.toml`), `ai-memory global init`, human-facing `ai-memory digest` / static HTML `view`, `< 25 KB` split for `lifecycle.py`/`cli.py`/`memory_quality.py`, and MCP SDK 2.0 compatibility.

Evidence: `docs/improvement-plan-2026-12.md`.

## Phase 0 and Phase 1 implementation checkpoint

- Local `main` was fast-forwarded to `cc9c73e` (`v1.5.0`), the stale release worktree was removed, and `.venv` was installed editable with `.[mcp,test]`. Both December audit documents passed their original checksum checks. The verification script and `uv.lock` were retained under `scratch/`, and the active Cursor hooks and existing memory edits were preserved. The clean source baseline passed 553 tests with one skip.
- P1.1–P1.4 are implemented locally. The latest suite rerun in the editable venv passed 562 tests, one skip, and 149 subtests in 129.44 seconds. Ruff lint, Ruff format, and mypy passed at the implementation checkpoint.
- The `search-sermons` no-save eval completed in 17.133 seconds with score 93, exit code 1, and an empty `report_paths` list. The `priority_inflation` gate accounted for the failing result. The built-in coding-memory benchmark passed with recall of 1.0 with memory enabled and 0.0 with memory disabled.
- The Phase 1 evidence verification and Field Diary decisions are recorded in `decisions/evidence-verification-advisory-lines` and `decisions/field-diary-isolation-and-pruning`.

## Phase 2 implementation checkpoint

P2.1–P2.3 are implemented and verified in the local working tree on `main` at `cc9c73e`. The final suite finished with 568 tests passed, one skipped, and 149 passing subtests. Ruff lint, Ruff format, mypy, and the agent rule sync check passed.

- [Startup map packing](phase-two-startup-packing.md). `search-sermons` packed all 13 category maps in 3,371 of 4,000 tokens.
- [Semantic vector index](phase-two-semantic-index.md). Warm search embeds one query. The 500-note benchmark measured 75–86 ms with FastEmbed and 57–62 ms with the injected backend.
- [File-aware Turn-1 recall](phase-two-file-aware-recall.md) and [retrieval regressions](../tests/phase-two-retrieval-regressions.md). The full `search-sermons` sentence probe took 154–187 ms. The no-save eval scored 93 and exited 1 with the existing priority-inflation gate and fixture and evidence findings.

The implementation log is in `IMPLEMENTATION_SUMMARY.md`. The completed local checkpoint is Phase 2. Phase 3 fleet work and release work remain pending.

## December 5 remediation follow-up

The earlier checkpoints describe the phase builds. The current continuation is recorded in `architecture/remediation/next-session-december-2026` and the December 5 checkpoint in `docs/remediation-plan-2026-12.md`. The local build fixed the reproduced redaction and MCP 2 Doctor defects, migrated the search cache to SQLite schema 6, and fixed a passive-capture Git merge regression. Both Windows SDK suites passed 605 tests. The real FastEmbed warm target, macOS hook qualification, release, fleet warning-reduction target and applied P3.4 rollout remain open.

Resume with the FastEmbed measurement on the 500-note fixture before release qualification and fleet rollout.
