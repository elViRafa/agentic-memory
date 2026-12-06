# Memory Fabric — Phased Improvement Plan

**Date:** 2026-12-04\
**Based on:** [`docs/analysis-2026-12-multi-project-audit.md`](analysis-2026-12-multi-project-audit.md)\
**Target Baseline:** `v1.5.0` (`origin/main` @ `cc9c73e`) -> `v1.5.1` (P0) -> `v1.6.0` (P1) -> `v1.6.x` (P2) -> `v1.7.0` (P3)

> **Execution Constraint:** This document is a specification and rollout plan only. Reconcile Phase 0 git state before editing source files.

## Acceptance status as of December 5, 2026

The v1.7.1 follow-up and final workspace checks are tracked in the [December 5 closure report](remediation-plan-2026-12.md#december-5-follow-up-closure).

The audit records the original five-workspace baseline. The remediation checkpoint records release qualification, rollout checks, and the remaining acceptance gaps. [Multi-project audit](analysis-2026-12-multi-project-audit.md) · [Remediation and verification](remediation-plan-2026-12.md#december-5-acceptance-status)

| Item | Status | Evidence |
|---|---|---|
| P0.0 | Baseline passed | The editable checkout and local `main` reached the specified v1.5.0 commit and the original release worktree was removed. The primary checkout has ongoing work at that baseline. The clean v1.7.0 release and follow-up candidate have separate worktrees. |
| P1.1 | Passed | The truncation regression and live no-save eval finish without the infinite loop. |
| P1.2 | Passed for the redactor | The release fixed path and URL corruption and retained secret detection. Existing damaged citations are tracked under P3.4. |
| P1.3 | Passed | Verification defaults to read-only. Store links resolve, stale lines remain advisory, and URI and home references are skipped. |
| P1.4 | Passed | Tests and benchmarks isolate the Field Diary. The diary supports a preview and explicit pruning of ephemeral entries. |
| P2.1 | Passed | The pilot startup pack included all 13 category maps within 4,000 tokens. Oversized fragments no longer stop packing and internal hash metadata stays out of the prompt. |
| P2.2 | Passed on v1.7.1 | The 500-note warm semantic maximum was 63.677 ms. Both probes passed on 576 notes using 553 retained and 23 synthetic notes. The exact December 4 replay remains unavailable. [Commands and evidence](remediation-plan-2026-12.md#december-5-follow-up-closure) |
| P2.3 | Passed | Turn-1 guidance supports task queries and open files. The regression confirms file evidence boosts the expected failure note. |
| P3.1 | Passed | Init preserves custom instructions and passes `sync-agents --check`. All five fleet sync checks pass. |
| P3.2 | Passed | Hook execution passed on Windows, Linux, and macOS. All five workspaces have repeatable upgrade previews. |
| P3.3 | Passed on v1.7.1 | retrieval-pilot finished at 8 Doctor warnings against a limit of eight. finance-workspace and android-relay met their limits. Two light Dreams created zero duplicate review records. [Commands and evidence](remediation-plan-2026-12.md#december-5-follow-up-closure) |
| P3.4 | Passed on v1.7.1 | Repaired all 27 pilot evidence findings and reviewed all 136 high-priority notes. All five workspaces passed evidence, rule sync, two empty upgrade previews, and no-save eval. [Commands and evidence](remediation-plan-2026-12.md#december-5-follow-up-closure) |
| P4.1 | Passed | The finance-shaped bootstrap fixture passes both steering usefulness checks and preserves custom steering. |
| P4.2 | Passed | Linked-repository recall and `repo:` evidence passed on disposable sister workspaces. Tier 0 initialization and read-back passed. |
| P4.3 | Passed on v1.7.1 | Ten fresh-process digests per workspace matched v1.7.0 byte for byte. Maxima were 236.300 ms and 222.843 ms. [Commands and evidence](remediation-plan-2026-12.md#december-5-follow-up-closure) |
| P4.4 | Passed | Both supported MCP SDK majors, cross-platform CI, coverage above 85%, and the Python module size limit passed on v1.7.1. [Qualification](remediation-plan-2026-12.md#december-5-follow-up-closure) |

---

## Phase 0 — Repository Reconciliation & Fleet Stabilization (Prerequisite)

### P0.0 — Reconcile `agentic-memory` Local `main` with `origin/main` (`v1.5.0`)
- **Goal & Problem Solved:** Local `main` (`917e80a`) is 1 commit behind `origin/main` (`cc9c73e`, tag `v1.5.0`, released from temp worktree `<temp-dir>/mf150-5910d560`), while the working tree holds modified pre-release files (`_evidence.py`, `_recall_fixture.py`, `docs/field-recall-2026-11.md`, `docs/recall-implementation.md`, etc.) and `.venv` points to an installed `1.5.0` package rather than editable `src/`.
- **Exact Files & Locations Affected:**
  - `<workspaces>/agentic-memory` git branches/worktree (`main`, `codex/release-1.5.0`, `<temp-dir>/mf150-5910d560`)
  - Unique untracked script `scripts/_verify_ask_spurgeon_improvements.py`
  - `.venv` editable install
- **Concrete Implementation Design:**
  1. Audit `git diff cc9c73e` for any local working-tree changes not already shipped in `v1.5.0`.
  2. Move any unique scratch verification scripts (e.g., `scripts/_verify_ask_spurgeon_improvements.py`) to `scratch/` if still needed.
  3. Discard redundant pre-1.5.0 dirty diffs or stash them, fast-forward `main` to `origin/main` (`cc9c73e`), and remove the temporary worktree `mf150-5910d560`.
  4. Run `pip install -e ".[mcp,test]"` inside `.venv` so `pytest` and CLI checks execute directly against `src/memory_fabric` (`install_kind() == "editable"`).
- **Verification / Acceptance Criteria:**
  - `git status --short` is clean on `main == origin/main` (`cc9c73e`).
  - `python -m memory_fabric.cli --version` reports `ai-memory 1.5.0` from `src/memory_fabric`.
  - Existing unit test suite passes (`pytest tests/`).
- **Effort Estimate:** `S`

---

## Phase 1 (P0) — Critical Bug Fixes: Reliability, Data Integrity & Safe Diagnostics (Target: `v1.5.1`)

### P1.1 — Fix Infinite CPU Loop in `_cap_section_text`
- **Goal & Problem Solved:** Eliminate the infinite loop that hangs `ai-memory eval` on `retrieval-pilot` when `_evaluate_retrieval_readiness` passes `max_tokens=80` (`cap=20`) and a section has a 67–93 char summary prefix.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/context.py`: `_cap_section_text()` (`L119-L135`)
  - `tests/test_retrieval.py` (or `tests/test_budget_honesty.py`)
- **Concrete Implementation Design:**
  1. Inside `_cap_section_text`, track `prev_len = len(text)` on every iteration of the shrinking loop.
  2. Use `rsplit("\n", 1)[0]` only if it strictly reduces the prefix length; otherwise fall back to character-level slicing (`content_only = text[: max(16, int(len(content_only) * 0.75))]`).
  3. Enforce a hard loop termination guard: if `len(next_text) >= prev_len` or `len(content_only) <= 16`, truncate directly to `max(0, cap * 3 - len("\n\n[truncated]\n"))` chars + `"\n\n[truncated]\n"` and `break`.
- **Verification / Acceptance Criteria:**
  - New regression test `test_cap_section_text_67_char_summary_at_80_token_budget` completes in `< 5 ms` and returns `estimate_tokens(result) <= cap` (or minimal `<= 16`-char stub).
  - `ai-memory --cwd <workspaces>/retrieval-pilot --json eval --no-save` terminates cleanly without hanging.
- **Effort Estimate:** `S`

### P1.2 — Fix Secret Scanner Path & URL Corruption
- **Goal & Problem Solved:** Stop `redact_secrets()` from corrupting legitimate relative file paths and model/artifact names >= 40 chars into `[REDACTED_SECRET].md` / `[REDACTED_SECRET].json`.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/security.py`: `_HIGH_ENTROPY_PATTERN`, `_looks_like_secret()`, `redact_secrets()` (`L24-L66`)
  - `tests/test_security.py` (or existing security test suite)
- **Concrete Implementation Design:**
  1. Remove `/` from `_HIGH_ENTROPY_PATTERN` (use `r"(?<![A-Za-z0-9+/=_-])[A-Za-z0-9+/=_-]{40,}(?![A-Za-z0-9+/=_-])"` or match contiguous tokens without `/`), so multi-segment filesystem paths and URLs are never treated as a single token.
  2. In `_looks_like_secret(value, full_match_context)`: skip strings that look like file basenames/paths (e.g., ending in known extensions `.md`, `.json`, `.py`, `.kt`, `.js`, `.ts`, `.yaml`, `.yml`, `.toml`, `.gguf`, `.safetensors`, `.log`, `.txt`), or hyphenated/underscored kebab/snake identifiers containing >= 3 words (`vast_cpt_s8_mhi_continue_remote` or `ot-local-probe-cursor-not-grok-bot-2026-11-13`) unless they have mixed high-entropy base64/hex distribution or appear on a secret key-value assignment line (`_KEY_VALUE_PATTERN`).
  3. Keep `_KEY_VALUE_PATTERN` and `_TOKEN_PATTERNS` (`sk-*`, `ghp_*`, `AKIA*`) plus JWT (`eyJ...`) detection intact.
- **Verification / Acceptance Criteria:**
  - Unit tests verify that `continued_pretrain/kaggle/runpod_cpt_v3/vast_cpt_s8_mhi_continue/fetch/mhi_continue_launcher.log`, `fine_tuning/VULTR_RUNBOOK_SFT.md`, and `app/src/main/java/org/notificationrelay/MercadoPagoPixDepositRule.kt` produce `0` redactions.
  - Real high-entropy secrets (`sk-...`, `ghp_...`, `AKIA...`, `API_KEY=...`, raw 44-char base64 tokens) continue to be redacted 100%.
- **Effort Estimate:** `S`

### P1.3 — Fix `verify_evidence` Classification, `stale-line` Semantics & Safe Read-Only Default
- **Goal & Problem Solved:** Stop `ai-memory verify` from flagging cross-memory `store_path` links, `hf://` URIs, and `~/` paths as broken, stop line-number shifts from suppressing valid architectural notes, and add `--check` / `--apply` flags so `verify` does not mutate files unexpectedly.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/verify.py`: `_classify_ref()`, `_check_path_ref()`, `verify_evidence()` (`L36-L170`)
  - `src/memory_fabric/storage/_evidence.py`: `evidence_state()`
  - `src/memory_fabric/cli.py`: `verify` subparser and handler
  - `tests/test_verify.py`
- **Concrete Implementation Design:**
  1. **Ref Classification:**
     - Recognize generic URI schemes (`^[a-zA-Z][a-zA-Z0-9+.-]*://` — covering `hf://`, `s3://`, `gs://`, `http://`, `https://`) and home-relative paths (`~/...`) as `"unverifiable"` (`skipped`).
     - Recognize internal store citations (`store:<path>`, `.ai-memory/memory-store/<path>`, or bare `<category>/<slug>` when `(memory_dir / "memory-store" / f"{ref}.md").exists()` or matching `store_path` pattern without source extension) as `"store_ref"`, verifying resolution inside `memory_dir / "memory-store"` rather than repo root.
  2. **Soft `stale-line` vs `broken-evidence`:**
     - When a cited file *exists* at `root / rel_path` but `line_no > line_count`, report it under `stale_lines` (setting `review_status: stale-line` instead of `broken-evidence`).
     - In `evidence_state()` (`_evidence.py`), treat `stale-line` as `"current"` (or advisory warning) rather than `"broken"`, so routine refactoring of `LevelManager.js` or `GameScene.js` never suppresses valid memories from search/packs.
  3. **Non-Mutating Default / `--check` vs `--apply`:**
     - Add `--check` (read-only exit-code check for CI, `mark_broken=False`) and `--apply` (`mark_broken=True`) to `ai-memory verify`; default CLI `verify` to `--check` (or emit explicit warning if mutating, matching `dream` and `sync-agents --check`).
- **Verification / Acceptance Criteria:**
  - `verify` on fixtures containing `hf://...`, `~/...`, `fine-tuning/some-note`, and `src/file.js:9999` (where `src/file.js` has 40 lines) classifies them accurately and does **not** mark any of them `broken-evidence`.
  - `ai-memory verify --check` never writes to disk.
- **Effort Estimate:** `M`

### P1.4 — Isolate `pytest` & `bench` from User's Production Field Diary
- **Goal & Problem Solved:** Prevent unit tests and benchmarks from polluting `%APPDATA%/memory-fabric/diary` (which accumulated `2,670+` fake `tmp_path` projects / > 50% of all 12,443 events).
- **Exact Files & Functions Affected:**
  - `tests/conftest.py` (new or updated session autouse fixture)
  - `src/memory_fabric/eval/bench.py`, `benchmarks/coding-memory/search_latency.py`
  - `src/memory_fabric/diary/analyze.py` & `cli.py` (`diary prune-ephemeral`)
- **Concrete Implementation Design:**
  1. Add an `autouse=True, scope="session"` fixture in `tests/conftest.py` setting `os.environ.setdefault("MEMORY_FABRIC_DIARY", "0")` (and ensuring temporary `MEMORY_FABRIC_HOME` isolation if any test clears `MEMORY_FABRIC_DIARY`).
  2. Force `MEMORY_FABRIC_DIARY=0` inside `bench.py` and `search_latency.py` runner scopes.
  3. Add `ai-memory diary prune-ephemeral` (or `--exclude-ephemeral` in `diary analyze` / `pack`) to filter/clean historical `tmp_path` test noise (projects with `<= 2` events or synthetic benchmark queries).
- **Verification / Acceptance Criteria:**
  - Running `pytest tests/` adds `0` events to `%APPDATA%/memory-fabric/diary`.
  - `diary analyze` rollup signals reflect real workspaces cleanly.
- **Effort Estimate:** `S`

---

## Phase 2 (P1) — High-Signal Startup Context, Fast Eval/Semantic Search & Proactive Task Recall (Target: `v1.6.0`)

### P2.1 — Fix Maps-First Startup Packing & Frontmatter Token Waste
- **Goal & Problem Solved:** Stop `store/index` from consuming 1,000 startup tokens and evicting domain maps (`architecture.md`, `decisions.md`, `failures.md`, etc.), fix head-of-line `break` in `_pack_sections`, and strip internal MD5 hashes from prompt fragments.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/context.py`: `_collect_startup_maps()` (`L294-L325`), `_pack_sections()` (`L691-L761`), `_format_fragment()`, `_load_always_on()` (`L271`)
  - `tests/test_retrieval.py`, `tests/test_budget_honesty.py`
- **Concrete Implementation Design:**
  1. **Drop `store/index` from no-query maps-first startup:** In `_collect_startup_maps`, include `local/index` and all category maps (`architecture.md`, `decisions.md`, etc.), but omit `memory-store/index.md` (`store/index`) whenever at least one category map exists. Agents already get a notice pointing to `keyword_search_tool` or `read_memory_store_tool("index")` on demand.
  2. **Replace `break` with `continue` on oversized items in `_pack_sections`:** When `cost > packable` for a single map/entry, append its key to `omitted`, keep `budget_exhausted = False` (or only stop when `packable < _MIN_VIABLE_FRAGMENT_TOKENS`, e.g., 40 tokens), and continue checking smaller remaining maps so compact `decisions.md` / `schemas.md` / `failures.md` still fit.
  3. **Compact prompt fragment headers:** Replace full YAML `dump_frontmatter(metadata, body)` inside `read_combined_context` / `context_for_task` output fragments with a lightweight 1-line metadata header (`<!-- memory-fabric:local/architecture | priority=high | updated=2026-12-03 -->`), stripping `summary_hash`, `store_fingerprint`, `body_hash`, `consolidation_hash`, `schema_version`, `generated`, and `generated_from`. (Keep full YAML on disk and in `read_section` / `read_memory_store` if needed.)
- **Verification / Acceptance Criteria:**
  - On a 576-file fixture (`retrieval-pilot` shape), maps-first startup includes `architecture`, `decisions`, `bugs`, `failures`, `schemas`, `debt`, and `fine-tuning` maps without `store/index` truncation.
  - Token count per map fragment drops by ~15–20% with zero regression in `test_budget_honesty.py` or `test_recall_delivery.py`.
- **Effort Estimate:** `M`

### P2.2 — Persist Semantic Embeddings in SQLite Index & Optimize `_sentence_search_probe`
- **Goal & Problem Solved:** Eliminate 14–26s per-query CPU embedding stalls when `fastembed` is installed, and reduce `eval`'s `_sentence_search_probe` on 576 notes from `12.45s` to `< 150 ms`.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/index.py`: schema migration (`embeddings` table) + sync/load helpers
  - `src/memory_fabric/storage/search.py`: `_blend_semantic_hits()` (`L385-L418`)
  - `src/memory_fabric/storage/semantic.py`
  - `src/memory_fabric/eval/memory_quality.py`: `_sentence_search_probe()`, `_horizontally_adjacent()` (`L482-L570`)
- **Concrete Implementation Design:**
  1. **Persistent Embedding Cache in `private/index.db`:**
     - Add table `embeddings (path TEXT, model TEXT, content_hash TEXT, dim INTEGER, vector BLOB, PRIMARY KEY (path, model))`.
     - Only compute `embed_texts` for rows whose `content_hash` changed or is absent from `embeddings`; store `struct`-packed float32 vectors in SQLite.
     - At query time in `_blend_semantic_hits`, embed **only the 1 query string** and score against cached vectors from SQLite (or run semantic blending only when `MEMORY_FABRIC_SEMANTIC=1` is explicitly enabled or cached vectors exist, avoiding surprise 15s cold model loads during `eval` / `bench`).
  2. **Fast `_sentence_search_probe`:**
     - Pre-compute `folded_body` once per file instead of calling `unicodedata.normalize("NFKD", body)` inside the nested `(left, right)` loop (`38,016` times on 576 notes).
     - Sort/check candidate score `doc_freq[left] + doc_freq[right] >= chosen[0]` **before** calling `_horizontally_adjacent` (branch-and-bound pruning), and use simple pre-tokenized line word-pair adjacency instead of compiling 2 regexes per pair.
- **Verification / Acceptance Criteria:**
  - Warm semantic search with 500 notes runs in `< 100 ms` (after initial index build) using mocked/injected embedder and real `fastembed`.
  - `_sentence_search_probe` on `retrieval-pilot` (576 notes) completes in `< 200 ms`.
- **Effort Estimate:** `M`

### P2.3 — Task-Aware Turn-1 Bootstrap & File-Context Failure Boosting
- **Goal & Problem Solved:** Shift agents from blind `read_combined_context_tool(cwd)` startup dumps (`474` calls vs `96` task packs) to Turn-1 task-scoped + file-aware recall so relevant decisions and past failures surface automatically before code is edited.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/templates.py`: `MEMORY_INSTRUCTIONS`, `THIN_CURSOR_RULE`, `build_agent_router_skill()`
  - `src/memory_fabric/server.py`: `read_combined_context_tool` / `context_for_task_tool` docstrings & parameters
  - `src/memory_fabric/storage/retrieve.py`: `context_for_task()`, `_rank_candidates()`
- **Concrete Implementation Design:**
  1. **Optional `files_open` on `read_combined_context_tool` (or unified Turn-1 guidance):** Allow agents at Turn 1 to pass `query="<user task summary>"` (and optionally `files_open`) directly to `read_combined_context_tool` or call `context_for_task_tool(cwd, query, files_open)` right after reading startup steering/maps. Update Rule #3 in `templates.py` to instruct: *"If you already know the user's task or open files, pass `query` (or call `context_for_task_tool`) on Turn 1 instead of a blind dump."*
  2. **Stronger `files_open` Signal in `retrieve.py`:** In `_rank_candidates`, match `files_open` not only against body text via `open_file_reference` but also against each note's `evidence` frontmatter list (`store_path` / file paths / basenames), boosting matching `failures/` and `decisions/` entries so past bugs on an edited file surface immediately.
- **Verification / Acceptance Criteria:**
  - Unit test in `tests/test_retrieval.py` confirms that calling `context_for_task(cwd, query="fix jump", files_open=["src/scenes/GameScene.js"])` ranks a `failures/` note citing `src/scenes/GameScene.js` in `evidence` into the top pack even with minimal keyword overlap.
  - `sync-agents` updates rule templates cleanly; `test_mcp_contract.py` passes.
- **Effort Estimate:** `M`

---

## Phase 3 (P2) — Multi-Project Fleet Hygiene, Windows Hooks & Lifecycle Automation (Target: `v1.6.x`)

### P3.1 — Fix `init` + `sync-agents` Onboarding & Existing `AGENTS.md` Merging
- **Goal & Problem Solved:** Prevent onboarding blind spots like `android-relay` (where `AGENTS.md` had no Memory Fabric rules and `read_combined_context_tool` was called only 2×) and eliminate `sync-agents --check` failures on 4/5 repos.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/lifecycle.py`: `initialize_memory_fabric()`, `sync_agent_instructions()`
  - `src/memory_fabric/templates.py`: `INSTRUCTIONS_BLOCK_START`, `INSTRUCTIONS_BLOCK_END`
  - `tests/test_directives.py` / `tests/test_lifecycle.py`
- **Concrete Implementation Design:**
  1. Call `sync_agent_instructions(cwd)` automatically at the end of `initialize_memory_fabric(cwd)` so `.agents/rules/project-directives.*`, `.agents/skills/INDEX.md`, and `AGENTS.md` are always in sync from minute zero.
  2. When `AGENTS.md` already exists **without** `<!-- >>> memory-fabric:instructions >>> -->` markers (e.g., `android-relay`), inject the managed block non-destructively (appending after existing repo content with a `---` separator) instead of leaving `AGENTS.md` unpatched or warning.
  3. Add `--clean-legacy` (or automatic migration) to strip duplicate pre-1.1 unmanaged Memory Fabric blocks sitting outside managed markers in `AGENTS.md` (`agentic-memory`, `retrieval-pilot`, `game-workspace`).
- **Verification / Acceptance Criteria:**
  - `ai-memory init` on a repo with a pre-existing custom `AGENTS.md` preserves user prose AND passes `ai-memory sync-agents --check` immediately (`exit 0`).
- **Effort Estimate:** `M`

### P3.2 — Windows-Safe Client Hooks & Fleet Upgrade Command (`upgrade-workspace` / `doctor --fix`)
- **Goal & Problem Solved:** Fix POSIX-specific command strings in `.cursor/hooks.json` on Windows, eliminate stale `.git/hooks` binary paths (`Python314\Scripts`), and provide a one-command fleet sync/upgrade tool.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/client_hooks.py`: `_build_cursor_managed_hooks()` (`L605-L624`)
  - `src/memory_fabric/cli.py`: new `hook-run` internal subcommand and `upgrade-workspace` (or `doctor --fix`) command
  - `src/memory_fabric/storage/lifecycle.py`
- **Concrete Implementation Design:**
  1. **Cross-Platform Cursor Hook Runner:** Add `ai-memory --cwd "<cwd>" hook-run <cursor-stop|cursor-precompact>` so `.cursor/hooks.json` invokes a single quoted executable with zero `;`, `|| true`, or trailing `# memory-fabric-managed` shell comments (identify managed entries in `client_hooks.py` by `"--cwd" ... "hook-run"` or an optional JSON `"managedBy": "memory-fabric"` metadata field / wrapper subcommand). Python handles non-fatal dream errors internally and forwards `guard-journal`'s exit code `2` cleanly on both Windows and POSIX.
  2. **Workspace Upgrade / Auto-Repair (`ai-memory doctor --fix` or `ai-memory upgrade-workspace`):**
     - Re-installs `.git/hooks` if pointing to a missing binary or old `dream` hook (`retrieval-pilot`).
     - Re-registers git merge driver (`init --merge-driver`) when `.gitattributes` declares it.
     - Runs `sync-agents` and `dream --mode light --apply` when maps or `memory-store/index.md` are stale.
     - Supports `--scan-dir <parent>` to audit/upgrade sibling workspaces (`<workspaces>/`) in one run.
- **Verification / Acceptance Criteria:**
  - `.cursor/hooks.json` executes cleanly under Windows `cmd.exe`, PowerShell, and POSIX `/bin/sh`.
  - `test_hooks_e2e.py` passes on Windows and Linux/macOS CI.
- **Effort Estimate:** `M`

### P3.3 — Fix Review Queue Pollution, `doctor` False Positives & Handoff Sprawl
- **Goal & Problem Solved:** Stop `contradictions.py` from generating duplicate self-referential review files inside `memory-store/reviews/`, eliminate 170+ noisy `doctor` warnings, and prevent `next-session-*` handoffs from piling up.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/contradictions.py`
  - `src/memory_fabric/storage/review.py`
  - `src/memory_fabric/storage/lifecycle.py` (doctor checks: resolved-high, accent-mangled slugs)
  - `src/memory_fabric/storage/store.py` & `close.py`
- **Concrete Implementation Design:**
  1. **Out-of-Store Review Queue:** Exclude `reviews/` (and `memory-store/reviews/`) from `contradictions.py` input scanning and map generation immediately; move pending contradiction/prose review items to `.ai-memory/evals/reviews.json` (with deduplication by normalized `(source_a, source_b, kind)` key). Surface a concise digest of pending reviews in `dream` / `session-start` so agents or humans actually consume them.
  2. **Clean Up `doctor` False Positives:**
     - Skip `memory-store/index.md`, `generated: true` maps, and `role: posture` files in the *"priority=high but body looks resolved"* check.
     - Fix the accent-mangled slug heuristic: only warn when the filename contains suspicious stripped single-char splits (e.g., `se-o`, `gr-fico`, `importa-o`) **and** NFKD-folded title words differ from the slug solely by dropped non-ASCII characters — never warn on `YYYY-MM-DD` episodic dates or concise manual slugs (`phase-d-audio-and-assets`, `v2-phase-d-complete`).
  3. **Handoff Auto-Supersession & Priority Discipline:**
     - Add `role: handoff` for `next-session*` and `*handoff*` slugs. New unscoped top-level handoffs enter their category's default lane and close prior open handoffs in that lane with `superseded_by`. Explicit lanes and nested folders preserve independent work. Review existing unscoped handoffs individually before assigning lanes or closing them.
     - Default `write_memory_store` to `priority: medium` (auto-downgrading `*-complete` / `episodic/*` notes from `high` unless `role: posture` or `role: steering` or explicit override).
- **Verification / Acceptance Criteria:**
  - Running `dream --mode light --apply` twice on `retrieval-pilot` creates `0` duplicate review records.
  - `doctor` warning count on `finance-workspace`, `android-relay`, and `retrieval-pilot` drops by > 75% (zero `memory-store/index.md` or `YYYY-MM-DD` false warnings).
- **Effort Estimate:** `M`

### P3.4 — Downstream Rollout Playbook (Post Phase 1–3 Execution Checklist)
Once Phases 1–3 ship in `memory-fabric`, execute the following concrete cleanup across the 5 audited repositories:
1. **`agentic-memory`:** Run `ai-memory sync-agents`, `ai-memory dream --mode light --apply`, `ai-memory clean` (prune 3 old candidate dirs), fix `AGENTS.md` legacy block, demote resolved `high` debt/ADR entries, and add `.ai-memory/evals/retrieval.yaml` (5–10 real retrieval regression cases).
2. **`retrieval-pilot`:** Upgrade `retrieval-pilot/.venv` to `>= 1.6.x`; re-run `ai-memory install --client cursor --project --with-hooks` and `ai-memory init --install-hooks --merge-driver`; fix `[REDACTED_SECRET]` strings in affected notes; clear/re-verify `broken-evidence` flags with fixed `verify`; drain/archive the 47 pending reviews & 20+ old `next-session-*` handoffs; run `sync-agents` and add `.ai-memory/evals/retrieval.yaml`.
3. **`game-workspace`:** Run `ai-memory migrate` on legacy `decisions.md` and `debt.md`; re-run `ai-memory init --install-hooks --merge-driver` (fixing missing `Python314` hook path) and `install --client cursor --with-hooks`; clean `AGENTS.md` outside-marker duplicate block; re-verify 9 stale-line/asset citations; add `.ai-memory/evals/retrieval.yaml`.
4. **`finance-workspace`:** Populate `.ai-memory/framework-rules.md` (FastAPI/SQLite/React/pytest rules, `pix_rules.yaml` precedence) and `ubiquitous-language.md` (`FIN-03`–`FIN-12`, `Agenda`, `Inbox`, `Conciliação`); run `ai-memory sync-agents` and commit `.cursor/`, `.windsurf/`, `CLAUDE.md`; install git + Cursor hooks; add `.ai-memory/evals/retrieval.yaml`.
5. **`android-relay`:** Populate `.ai-memory/ubiquitous-language.md` (`Generic v1`, `RelayRepository`, `Send now`, `ActiveCapture`); run `ai-memory sync-agents` so `AGENTS.md` gets the Memory Fabric block; fix/update `approved-pix-alerts` evidence path; install git + Cursor hooks.

---

## Phase 4 (P3) — Strategic Capabilities: Bootstrap, Sister Repos, Human Views & MCP 2.0 (Target: `v1.7+`)

### P4.1 — `ai-memory bootstrap`: Cold-Start Steering Generator
- **Goal & Problem Solved:** Eliminate empty placeholder `framework-rules.md` and `ubiquitous-language.md` files on newly initialized projects (`finance-workspace`, `android-relay`).
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/bootstrap.py` (new), `cli.py` (`ai-memory bootstrap [--apply]`)
- **Concrete Implementation Design:** Inspect repo manifests (`pyproject.toml`, `package.json`, `build.gradle.kts`, `Cargo.toml`, `README.md`, test directory names) deterministically (no LLM required; optional LLM polish if configured) to generate a concise starter `framework-rules.md` and `ubiquitous-language.md` preview, then run `sync-agents`.
- **Verification / Acceptance Criteria:** `ai-memory bootstrap` on `finance-workspace`-like fixture produces a non-placeholder `framework-rules.md` passing `eval`'s `coding_usefulness` check.
- **Effort Estimate:** `M`

### P4.2 — Linked Sister Repositories & First-Class Global Memory
- **Goal & Problem Solved:** Support multi-repo architectures (`finance-workspace` <-> `android-relay`) and activate unused developer-wide `global/directives.md` (`Tier 0`).
- **Exact Files & Functions Affected:**
  - `.ai-memory/config.toml` schema + `paths.py`, `storage/verify.py`, `storage/search.py`, `storage/retrieve.py`
  - `cli.py` (`ai-memory global init`), `server.py` (`read_global_memory_tool`)
- **Concrete Implementation Design:**
  1. Allow `related_repos = ["../finance-workspace"]` (or named map `{ finance-workspace = "../finance-workspace" }`) in `.ai-memory/config.toml`. `verify_evidence` resolves `repo:<name>/<path>` when configured locally; `keyword_search` / `context_for_task` support `include_related=True` (read-only cross-repo search with `[related:<name>]` source labels).
  2. Add `ai-memory global init` to scaffold `%APPDATA%/memory-fabric/global/directives.md` with concise developer preferences so Tier 0 warnings disappear and cross-project personal standards work out of the box.
- **Verification / Acceptance Criteria:** Cross-repo query from `android-relay` retrieves `finance-workspace`'s `decisions/mobile-notification-relay` when `related_repos` is configured; `repo:` evidence resolves cleanly.
- **Effort Estimate:** `L`

### P4.3 — Human-Centric Memory Views (`ai-memory digest` & Static Explorer)
- **Goal & Problem Solved:** Serve human developers directly and reduce dual-write overhead between `IMPLEMENTATION_SUMMARY.md` / `IMPROVEMENT_PLAN.md` and `.ai-memory/`.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/digest.py` (new), `cli.py` (`ai-memory digest`, `ai-memory view`)
- **Concrete Implementation Design:**
  1. `ai-memory digest [--since 7d] [--out RECENT_CHANGES.md]` compiles recent `episodic/`, `decisions/`, and `failures/` into a clean chronological human summary.
  2. `ai-memory view` generates a self-contained static HTML page in `.ai-memory/private/viewer.html` (no server required) showing active postures, category maps, supersession graphs, and failure frequency counts.
- **Verification / Acceptance Criteria:** `ai-memory digest` generates deterministic Markdown from `retrieval-pilot` and `finance-workspace` stores in `< 500 ms`.
- **Effort Estimate:** `M`

### P4.4 — Codebase Modularity, Diary Client Attribution & MCP SDK 2.0 Migration
- **Goal & Problem Solved:** Restore module size discipline (< 25 KB), improve diary telemetry accuracy, and lift the `mcp<2` dependency pin.
- **Exact Files & Functions Affected:**
  - `src/memory_fabric/storage/lifecycle.py` (77.0 KB) -> split into `init.py`, `doctor.py`, `sync_agents.py`, `hooks.py`
  - `src/memory_fabric/cli.py` (48.6 KB) -> split subcommand handlers into `cli/` package
  - `src/memory_fabric/eval/memory_quality.py` (48.3 KB) -> extract fixture/probe helpers
  - `src/memory_fabric/diary/instrument.py`: add `antigravity`, `windsurf`, `cline`, `claude-desktop` and capture MCP `clientInfo.name` in `server.py`
  - `src/memory_fabric/server.py` & `pyproject.toml`: support `mcp>=1.21.1,<3` (`mcp.server.mcpserver` compatibility layer alongside `FastMCP`). SDK 1.21.1 is the earliest verified high-level server contract.
- **Verification / Acceptance Criteria:**
  - No file in `src/memory_fabric/` exceeds 25 KB; `ruff`, `mypy`, `pytest --cov` (>= 85%), and `test_mcp_contract.py` pass across both MCP SDK 1.x and 2.x.
- **Effort Estimate:** `L`

---

## Summary Roadmap Matrix

| Phase | Target | Key Deliverables | Primary Impact |
|---|---|---|---|
| **Phase 0** | Immediate | Reconcile `main` with `v1.5.0`, remove temp worktree, editable `.venv` | Clean dev baseline |
| **Phase 1 (P0)** | `v1.5.1` | Fix `_cap_section_text` hang, `security.py` path corruption, `verify` store/URI/`stale-line`/`--check`, diary test isolation | Stops active bugs & data/recall loss |
| **Phase 2 (P1)** | `v1.6.0` | Drop `store/index` from startup, fix `_pack_sections` `break`, compact headers, SQLite embedding cache, fast eval probe, task-aware Turn-1 + `files_open` boost | High-signal recall & < 200ms speed |
| **Phase 3 (P2)** | `v1.6.x` | Auto `sync-agents` on `init`, Windows-safe Cursor hooks, `upgrade-workspace`, out-of-store reviews, clean `doctor`, handoff auto-supersession, 4-repo rollout | Zero fleet drift & noisy warnings |
| **Phase 4 (P3)** | `v1.7+` | `ai-memory bootstrap`, sister-repo linking + global init, `digest`/`view` for humans, < 25 KB module split, MCP SDK 2.0 | Multi-repo & human-first UX |
