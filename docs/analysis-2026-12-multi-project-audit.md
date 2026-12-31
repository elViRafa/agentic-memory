# Memory Fabric — Multi-Project Audit & Strategic Analysis

**Date:** 2026-12-04  
**Scope:** Core engine (`agentic-memory`, `.venv` at `v1.5.0`, local `main` at `917e80a` / dirty working tree vs `origin/main` `cc9c73e`) and four active downstream workspaces:
- [`search-sermons`](file:///C:/Users/rafael/Projetos/search-sermons) — Python Streamlit + LlamaIndex RAG & Qwen/Gemma CPT/SFT ML pipeline (**576** granular memories, **3,034** MCP calls)
- [`GamePilgrimProgress`](file:///C:/Users/rafael/Projetos/GamePilgrimProgress) — JavaScript / Phaser 4 / Vite / Capacitor bilingual 2D game (**122** memories, **394** MCP calls)
- [`Controle-gastos`](file:///C:/Users/rafael/Projetos/Controle-gastos) — Python FastAPI + SQLite + React SPA personal finance platform (**74** memories, **329** MCP calls)
- [`notification-droid`](file:///C:/Users/rafael/Projetos/notification-droid) — Kotlin / Android Room / WorkManager notification relay app (**20** memories, **91** MCP calls)

---

## 1. Executive Summary

Memory Fabric's core thesis is **validated in real-world engineering**. Across five heterogeneous repositories (`863` total granular memories and `3,952` recorded MCP tool calls at a `< 0.3%` tool failure rate), AI coding agents reliably capture architectural decisions, bug/failure resolutions (`149` failure records in the four downstream repos alone), live operational posture, and daily episodic journals as human-reviewable, Git-native Markdown files.

At the same time, cross-project empirical inspection shows that Memory Fabric has crossed an inflection point where **scale, silent defects, and passive retrieval ergonomics** undermine trust:

1. **Three critical bugs actively break diagnostics, corrupt stored paths, or suppress valid memories:**
   - An infinite CPU loop in `_cap_section_text` ([`context.py`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/storage/context.py#L119-L135)) causes `ai-memory eval` to hang indefinitely on `search-sermons`.
   - The high-entropy secret scanner in [`security.py`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/security.py#L24-L66) matches `/` in file paths and URLs, silently corrupting long relative paths into `[REDACTED_SECRET].md` / `[REDACTED_SECRET].json`.
   - `verify_evidence` ([`verify.py`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/storage/verify.py#L36-L161)) treats cross-memory `store_path` citations, `hf://` URIs, and `~/` paths as missing repo files, and mutates them in place (`mark_broken=True` with no `--check`/`--dry-run` flag) to `review_status: broken-evidence` — which [`search.py`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/storage/search.py#L334) and `retrieve.py` then **hide from current guidance**.
2. **Startup context still wastes tokens on directory tables while starving domain maps:** `_collect_startup_maps` packs `memory-store/index.md` (`store/index`, a full alphabetical table), consuming up to 1,000 tokens just to list `A–B` and evicting `architecture.md`, `decisions.md`, `failures.md`, and domain maps (`12` omitted in `search-sermons`, `13` in `GamePilgrimProgress`), worsened by head-of-line `break` in `_pack_sections` and verbose YAML hash headers.
3. **Retrieval is still mostly blind at session start:** `read_combined_context_tool` (`474` calls across the 5 repos) outnumbers `context_for_task_tool` (`96` calls) nearly **5-to-1** because agents follow Mandatory Startup Rule #3 blindly instead of passing the Turn-1 task query and open files.
4. **Operational drift and unconsumed queues accumulate across the fleet:** `4/5` projects fail `sync-agents --check`; `search-sermons` runs `1.4.6` with `47` unpromoted reviews (`promote_review_tool` has **0** calls across all 5 projects) and `176/576` high-priority inflation; `Controle-gastos` and `notification-droid` run with empty placeholder steering files and zero git/Cursor hooks; and `pytest` has polluted the local Field Diary with `2,670+` ephemeral `tmp_path` test projects.

---

## 2. Cross-Project Empirical Scorecard

All figures below were measured directly on 2026-12-04 using `v1.5.0` CLI/library checks (`MEMORY_FABRIC_DIARY=0`) and the local Field Diary (`12,443` total events across `2,679` recorded `project_id`s).

| Project | Stack | Engine / MCP Pin | Granular Memories (7d) | Episodic / Captures | MCP Calls (Fail %) | Startup Pack (Tokens, Incl / Omit) | `sync-agents --check` | `verify` | `doctor` Warnings | `eval` Score & Status |
|---|---|---|---:|---:|---:|---|---|---|---:|---|
| **`agentic-memory`** | Python 3.11+ CLI & MCP server | `.venv` `1.5.0` (local `main` behind `origin/main`, dirty tree) | `71` (`0`) | `16` / `0` | `104` (`0.0%`) | `3,341 / 4,000` (`5` incl / `7` omit) | **FAIL** (5 files) | **PASS** (`12/12`) | `27` | **87 (`fail`)** — 5 stale maps, no retrieval fixture, 46% high-priority inflation |
| **`search-sermons`** | Python Streamlit + LlamaIndex + Qwen/Gemma CPT/SFT | `.venv` **`1.4.6`** (pinned in `.mcp.json` / `.cursor`) | **`576`** (`83`) | `81` / **`1`** | **`3,034`** (`0.20%`) | `3,965 / 4,000` (`6` incl / **`12` omit**) | **FAIL** (1 file: `INDEX.md`) | **FAIL** (`69/254` broken) | `37+` (50 contradictions, 47 reviews) | **HANGS** (`_cap_section_text`); **92 (`fail`)** bypassing `retrieval_readiness` (`12.45s` `retrieval_quality`) |
| **`GamePilgrimProgress`** | JS / Phaser 4 / Vite / Capacitor | Global MCP (no local `.mcp.json`) | `122` (`16`) | `9` / `8` | `394` (`0.0%`) | `3,826 / 4,000` (`6` incl / **`13` omit**) | **PASS** (`0` drift) | **FAIL** (`9/54` broken lines/assets) | `23` (legacy `debt.md`, `decisions.md`) | **94 (`fail`)** — missing retrieval fixture, 24% high-priority inflation, 9 broken citations |
| **`Controle-gastos`** | Python FastAPI + SQLite + React SPA | Global MCP (no local `.mcp.json`) | `74` (`74`) | `8` / `0` | `329` (`0.91%`) | `3,559 / 4,000` (`8` incl / `2` omit) | **FAIL** (6 files, no directives) | **PASS** (`31/31`) | `12` | **89 (`pass`)** — both steering files still starter placeholders; no retrieval fixture |
| **`notification-droid`** | Kotlin / Android Room / WorkManager | Global MCP (no local `.mcp.json`) | `20` (`20`) | `3` / `0` | `91` (`0.0%`) | `3,485 / 4,000` (`10` incl / `0` omit) | **FAIL** (6 files, `AGENTS.md` unpatched) | **FAIL** (`1/11` broken) | `9` | **95 (`pass`)** — `ubiquitous-language.md` placeholder; `read_combined_context` called only **2×** |

### Field Diary Tool-Mix Breakdown (5 Audited Projects)

| Project | `write_memory_store` | `read_memory_store` | `write_session_journal` | `keyword_search` | `read_combined_context` | `write_failure_memory` | `context_for_task` | `dream` / split-dream | `promote_review` | Searches (Zero-Hit %) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `agentic-memory` | 14 | 3 | 31 | 12 | 34 | 0 | 10 | 0 | 0 | 5 (`0.0%`) |
| `search-sermons` | 796 | 742 | 493 | 440 | 322 | 87 | 70 | 25 | 0 | 271 (`1.1%`) |
| `GamePilgrimProgress` | 108 | 78 | 53 | 19 | 52 | 27 | 8 | 23 | 0 | 30 (`6.7%`) |
| `Controle-gastos` | 58 | 49 | 84 | 22 | 64 | 29 | 5 | 14 | 0 | 25 (`12.0%`) |
| `notification-droid` | 24 | 25 | 9 | 11 | 2 | 6 | 3 | 6 | 0 | 11 (`18.2%`) |
| **Total (5 projects)** | **1,000** | **897** | **670** | **504** | **474** | **149** | **96** | **68** | **0** | **342 (`2.9%`)** |

---

## 3. Per-Project Usage Deep Dive

### 3.1 `search-sermons` — The Scale & Long-Running ML Ops Stress Test
- **How it uses Memory Fabric:** Heavily relies on Memory Fabric as an operational brain for multi-week GPU training (Kaggle, Vast.ai, RunPod), multi-agent workflows (`Forge`, `Foundry`, `Clerk`, `Scribe`, `Auditor`, `Refusal`), and parallel product lanes (`theology-chat-ot` vs `Ask Spurgeon` vs `spurgeon-qa-v2`).
- **What shines:**
  - **Rich steering:** `framework-rules.md` and `ubiquitous-language.md` clearly define product boundaries, ship gates (`useful_theology_chat`), and terminology.
  - **Live posture pinning:** `fine-tuning/current-posture-2026-10-31` is pinned right after steering in startup packs, keeping the canonical "what is live now" snapshot visible even at 576 notes.
  - **Failure accumulation:** `87` `write_failure_memory_tool` calls captured high-ROI pitfalls (GGUF vocab shifts, Unsloth SIGSEGV, Qwen3.5 `Qwen3_5ForConditionalGeneration` export requirements, RunPod REST/MCP quirks).
- **Where it hurts:**
  - **Stale pin + legacy git hooks:** `.venv` and `.mcp.json` / `.cursor/hooks.json` are still on `1.4.6`; `.git/hooks/pre-commit` and `post-commit` date back to `2026-06-04` (`python -m memory_fabric.cli dream` instead of `capture`), yielding only `1` commit capture across months of work.
  - **Handoff & priority sprawl:** `20+` unclosed `next-session-*` files and `176/576` (`31%`) `priority=high` notes (`median omitted_high=74.0` in diary).
  - **Unconsumed reviews & contradiction feedback loop:** `47` pending contradiction/prose reviews sit in `memory-store/reviews/` while `promote_review_tool` was called **0** times (`list_pending_reviews` 8×, `drop_review` 2×).
  - **Severe bug impact:** `eval` hangs indefinitely; `security.py` corrupted `25+` file citations into `[REDACTED_SECRET].md`/`.json`; `verify` marked `69` files as `broken-evidence`.

### 3.2 `GamePilgrimProgress` — Gold-Standard Domain Steering & Failure Learning
- **How it uses Memory Fabric:** Tracks level-by-level game design, Phaser 4 WebGL migration constraints, Arcade Physics constants, Playwright E2E test suites, and Android Capacitor packaging.
- **What shines:**
  - **Best `framework-rules.md` in the fleet:** Concrete, actionable engineering physics ($\le 90$px platform gaps with Burden vs ~176px unburdened, banning `Phaser.BlendModes.ERASE`, Coyote Time / Jump Buffering timings, i18n parity rules) paired with a thorough bilingual EN/PT `ubiquitous-language.md`.
  - **Cleanest `sync-agents` hygiene:** The only repository in the audit passing `sync-agents --check` (`0` drift).
  - **Active commit capture + failure logging:** `8` passive commit captures and `27` failure records (`Apollyon` damage signature, `DialogueScene` raw i18n keys, Boss Grace Leaves).
- **Where it hurts:**
  - **Map crowding:** `local/index` + `store/index` eat ~2,000 tokens at startup and evict `gameplay`, `levels`, `decisions`, `failures`, `testing`, and `debt` (`13` omitted sections).
  - **Line-number citation rot:** `9/54` checked files failed `verify` because source refactors shrank `src/utils/LevelManager.js` (to 41 lines) and `src/scenes/GameScene.js` (to 989 lines), breaking `file:line` citations like `LevelManager.js:1412` and marking those architectural notes `broken-evidence`.
  - **Unmigrated legacy root sections & broken hook path:** `debt.md` and `decisions.md` remain hand-written instead of generated maps; `.git/hooks` points to a nonexistent `Python314/Scripts/ai-memory.EXE` before falling back to PATH.

### 3.3 `Controle-gastos` — Rapid Feature Velocity & Clean Supersession, Cold-Start Steering Gap
- **How it uses Memory Fabric:** Documented `74` granular memories and `25` failure records in a single week across bank PDF parsers (Bradesco, XP, Mercado Pago, Nomad), SQLite schema/reconciliation (`FIN-03`–`FIN-12`), and a React SPA.
- **What shines:**
  - **Cleanest citation & supersession hygiene:** `31/31` evidence citations pass `verify`; actively uses v1.4.6 `supersedes:` / `closed by` chains (`decisions/fin06-deferred` -> `decisions/fin06-reactivated`, `decisions/v2-phase-d-handoff` -> `decisions/v2-phase-d-complete`); `0` contradictions.
- **Where it hurts:**
  - **Empty placeholder steering:** Both `framework-rules.md` and `ubiquitous-language.md` remain untouched starter boilerplate, wasting `254` always-on tokens every startup while failing `coding_usefulness` (`75/100`).
  - **Unsynced agent files & missing hooks:** Fails `sync-agents --check` on all 6 files (`project-directives` rules never generated); `.cursor/`, `.windsurf/`, and `CLAUDE.md` sit untracked in git; no `.cursor/hooks.json` or `.git/hooks`.

### 3.4 `notification-droid` — Onboarding Blind Spot & Cross-Repo Coupling
- **How it uses Memory Fabric:** Small (`20` memories), fresh Kotlin Android workspace acting as the mobile notification forwarder into `Controle-gastos`.
- **What shines:**
  - **Focused capture:** Captures real Android/Room/ADB pitfalls (`ADB reverse` TLS failures, Samsung USB debugging, `Send now` WorkManager backoff, Bradesco `'pra'` vs `'para'` delimiter mismatch).
  - **Compact startup fit:** All `10` sections fit within `3,485` tokens (`0` omitted).
- **Where it hurts:**
  - **Startup instruction blind spot:** The repo started with a generic `AGENTS.md` (no Memory Fabric managed markers), and `sync-agents` was never run after `init`. Because Antigravity/Codex read `AGENTS.md` rather than `.cursor/rules/`, agents called `read_combined_context_tool` only **2 times** across 9+ sessions (`9` journals written, `24` store writes, `2` startup reads).
  - **Cross-repo blind spot:** `notification-droid` and `Controle-gastos` share critical contracts (`Generic v1` HTTPS payload, Bradesco Pix `'para'` template, Nomad cancellation wording, XP purchase alert reconciliation), yet neither workspace can search or verify citations against the other.

---

## 4. Strengths of Memory Fabric

1. **Store-First, Git-Native Markdown Architecture:** Storing granular facts (`memory-store/<category>/<topic>.md`) in plain UTF-8 Markdown with YAML frontmatter makes AI memory diffable in PRs, inspectable by humans, offline-capable, and immune to vendor lock-in.
2. **Steering Layer & Multi-Client Guidelines Compiler (`sync-agents`):** Compiling `role: steering` sections into native instruction files (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/`, `.windsurf/rules/`, `.github/copilot-instructions.md`) plus `.agents/skills/agent-router` and `INDEX.md` ensures policy travels with the repo across IDEs.
3. **Failure Deduplication & Outdated-Memory Lifecycle (`v1.4.6`–`v1.5.0`):** `write_failure_memory_tool` prevents repeated mistake amnesia (`149` real records downstream), while `valid_from` / `closed_at` / `superseded_by` ("age is not truth") keeps standing ADRs valid indefinitely while preserving `Closed by <successor>` audit trails.
4. **Live Posture Pinning:** Automatic pinning of `current-posture` / `role: posture` entries solves the "what is true right now?" problem in fast-moving projects like `search-sermons`.
5. **Local-First Engineering Discipline:** Cross-process Windows locking (`locking.py`), custom Git merge driver (`merge_driver.py`), strict `mypy` + `ruff` + `82%` coverage gate, and an explicit opt-in, zero-network Field Diary (`diary/`) provide real observability without telemetry leaks.

---

## 5. Weaknesses & Verified Bugs (Ranked by Severity)

### W1 (Critical Bug) — Infinite CPU Loop in `_cap_section_text`
- **Where:** [`src/memory_fabric/storage/context.py#L119-L135`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/storage/context.py#L119-L135), triggered by [`src/memory_fabric/eval/memory_quality.py#L444`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/eval/memory_quality.py#L444).
- **Root Cause:** `eval`'s `_evaluate_retrieval_readiness` calls `read_combined_context(cwd, max_tokens=80)`. With `_FILE_SHARE_CAP_DEFAULT = 0.25`, `cap = 20` tokens. In `_cap_section_text`, if a summary prefix is 67–93 chars (e.g., `search-sermons`'s `current-posture`: `Summary: Canonical "what is live now" after theology-chat-ot export\n\n` = 67 chars) and `body` is chopped to `""`, `text` becomes `67 + "\n\n[truncated]\n"` = `81` chars (`estimate_tokens > 20`). Inside `while estimate_tokens(text) > cap and len(text) > 80:`, `int(81 * 0.85) = 68`; `.rsplit("\n", 1)[0]` strips only `"[truncated]\n"` and leaves the 67-char line intact; `+ "\n\n[truncated]\n"` restores `len(text) == 81` identically on every iteration forever.
- **Impact:** `ai-memory eval` hangs permanently at 100% CPU on `search-sermons` (and any workspace whose pinned/first section has a 67–93 char summary).

### W2 (Critical Data-Corruption Bug) — Secret Scanner Destroys Long File Paths & URLs
- **Where:** [`src/memory_fabric/security.py#L24-L66`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/security.py#L24-L66).
- **Root Cause:** `_HIGH_ENTROPY_PATTERN = re.compile(r"\b[A-Za-z0-9+/=_-]{40,}\b")` includes `/` (meant for base64). Any relative path or URL segment >= 40 chars containing uppercase, lowercase, and a digit (e.g. `continued_pretrain/kaggle/runpod_cpt_v3/vast_cpt_s8_mhi_continue/fetch/...` or `RUNBOOK_SFT_v2`) satisfies `_looks_like_secret` (Shannon entropy >= 3.5) and is rewritten to `[REDACTED_SECRET]`.
- **Impact:** Silently corrupted `25+` evidence paths and body references in `search-sermons` (`[REDACTED_SECRET].md`, `[REDACTED_SECRET].json`) and triggered false `safety_privacy` warnings (`index_secret_like_content:fail`).

### W3 (Critical Recall-Poisoning Bug) — `verify_evidence` Misclassifies Cross-Memory Refs & Mutates by Default
- **Where:** [`src/memory_fabric/storage/verify.py#L36-L161`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/storage/verify.py#L36-L161) and [`src/memory_fabric/storage/search.py#L334`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/storage/search.py#L334).
- **Root Cause:**
  1. `_classify_ref` only recognizes `commit:`, `repo:`, and `pr:/issue:/url:/http(s)://`. Cross-memory `store_path` links (`fine-tuning/sft-improve-refusal-slice-first`), `hf://...` model URIs, and `~/` paths are all classified as repo-relative `"path"` refs and marked missing.
  2. `verify` defaults to `mark_broken=True` (no `--check` / `--dry-run` CLI flag) and stamps `review_status: broken-evidence` into files on disk.
  3. In v1.5.0, `evidence_state()` marks `broken-evidence` as `"broken"`, and both `search.py` and `retrieve.py` **exclude `"broken"` notes from results** — turning `ai-memory verify` into a silent recall-suppression trap.
  4. Line-number citations (`LevelManager.js:1412` in `GamePilgrimProgress`) also trigger full `broken-evidence` suppression when a file is refactored, even though the file itself still exists.

### W4 (High — Retrieval & Token Efficiency) — `store/index` Crowding, Head-of-Line `break`, & Frontmatter Hash Bloat
- **Where:** [`src/memory_fabric/storage/context.py#L271, L303-L314, L748-L761`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/storage/context.py#L294-L325).
- **Root Cause:**
  1. `_collect_startup_maps` appends `memory-store/index.md` (`store/index`) alongside `local/index` and all category maps. In `search-sermons` and `GamePilgrimProgress`, `store/index` burns the full `1,000`-token per-file cap just listing alphabetical entries `A–B`, evicting `architecture`, `decisions`, `failures`, `gameplay`, `levels`, and `fine-tuning` (`12–13` omitted maps).
  2. In `_pack_sections` (`context.py:748-761`), the first map that does not fit triggers `budget_exhausted = True; break`, abandoning smaller maps later in the list that would easily fit the remaining budget.
  3. Every packed fragment calls `dump_frontmatter(metadata, body)`, sending internal hashes (`summary_hash`, `store_fingerprint`, `body_hash`, `consolidation_hash`, `schema_version`) into the LLM prompt (~15–18% of the 4,000-token startup budget).

### W5 (High — Latency) — Uncached Full-Corpus Semantic Re-Embedding & `O(N * 66 * |body|)` Eval Probe
- **Where:** [`src/memory_fabric/storage/search.py#L385-L418`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/storage/search.py#L385-L418) and [`src/memory_fabric/eval/memory_quality.py#L482-L570`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/eval/memory_quality.py#L482-L570).
- **Root Cause:**
  1. When `fastembed` (`memory-fabric[semantic]`) is installed, `MEMORY_FABRIC_SEMANTIC` defaults to `"1"` and `_blend_semantic_hits` calls `embed_texts([query, *(note.rank_text for note in current)])` on **every query**, recomputing CPU embeddings for all 500+ notes (~14–26s per search) instead of caching document vectors by `(content_hash, model)` in `.ai-memory/private/index.db`.
  2. `_sentence_search_probe` runs uncached `NFKD` + char-loop + 2 regexes per `(left, right)` pair across all files (`38,016` calls on 576 notes = `12.45s` even with `MEMORY_FABRIC_SEMANTIC=0`).

### W6 (High — Lifecycle & Signal-to-Noise) — Review Feedback Loop, `doctor` Noise, & Handoff Sprawl
- **Where:** `storage/contradictions.py`, `storage/review.py`, `storage/lifecycle.py`.
- **Root Cause:**
  1. Pending contradiction/prose reviews are written as Markdown files under `memory-store/reviews/`. Subsequent `contradictions.py` scans compare live notes *against* `memory-store/reviews/*.md`, spawning duplicate review files (`8` duplicates for `gemma4-chat-template-fix`, `5` for `memory-fabric-health-2026-11-03`) and polluting `reviews.md`. Meanwhile, `promote_review_tool` had **0** invocations across all 3,952 audited MCP calls.
  2. `doctor` flags generated `memory-store/index.md` as *"priority=high but body looks resolved"* in 4/5 projects, flags live `current-posture` files as resolved, and flags `YYYY-MM-DD` journals and concise slugs as *"accent-mangled"* (`170` warnings in `search-sermons`), burying real warnings.
  3. `next-session-*` handoffs do not auto-supersede prior handoffs in the same lane/category, causing 20+ stale handoffs to compete in search and drive `priority=high` inflation (`31%` in `search-sermons`, `46%` in `agentic-memory`).

### W7 (High — Fleet Drift & Windows Hook Fragility)
- **Where:** [`src/memory_fabric/client_hooks.py#L605-L624`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/client_hooks.py#L605-L624), `storage/lifecycle.py`, and workspace installations.
- **Root Cause:**
  1. `init` does not run `sync-agents` automatically and does not inject markers into pre-existing `AGENTS.md` files (`notification-droid`). `4/5` repos fail `sync-agents --check`.
  2. Cursor hook templates embed POSIX shell operators (`|| true;`, `# memory-fabric-managed`) that can misbehave under Windows `cmd.exe`, alongside stale `.git/hooks` pointing to deleted Python paths (`Python314/Scripts/ai-memory.EXE` in `GamePilgrimProgress`).
  3. Local `agentic-memory` `main` (`917e80a`) lags `origin/main` (`cc9c73e`, `v1.5.0`) while the working tree holds dirty pre-release edits against `v1.5.0`.

### W8 (Medium — Telemetry Pollution & Module Bloat)
- **Where:** `tests/`, [`src/memory_fabric/diary/instrument.py`](file:///c:/Users/rafael/Projetos/agentic-memory/src/memory_fabric/diary/instrument.py), `pyproject.toml`, `src/memory_fabric/`.
- **Root Cause:** `pytest` and `bench` run without disabling `MEMORY_FABRIC_DIARY=0`, polluting `%APPDATA%/memory-fabric/diary` with `2,670+` ephemeral `tmp_path` projects; `diary/instrument.py` omits `antigravity`, `windsurf`, `cline`, and `claude-desktop`; `mcp>=1.0.0,<2` blocks MCP SDK 2.0; and 10 source files exceed the 25 KB bar (`storage/lifecycle.py` is **77.0 KB**, `cli.py` **48.6 KB**, `eval/memory_quality.py` **48.3 KB**).

---

## 6. Strategic Analysis: What Else Matters for an AI Agent + Human Memory System

Beyond fixing bugs, the four downstream projects reveal four high-leverage product gaps tied directly to Memory Fabric's mission — helping **both AI agents and humans** remember decisions, failures, and tasks during development:

1. **Task-First & File-Aware Proactive Recall (Replacing Blind Startup Dumps):**
   Agents already know the user's Turn-1 prompt and open files, yet Rule #3 tells them to call `read_combined_context_tool(cwd)` with **no query** (`474` blind dumps vs `96` task-scoped packs). Making Turn-1 startup **task-aware** (`query` + `files_open`) and boosting memories whose `evidence:` or text cites the files currently being edited turns memory from passive storage into active guardrails ("before editing `GameScene.js`, note these 2 past regressions").
2. **Bridging Human ↔ Agent Memory (Ending Double-Write Documentation):**
   In 4/5 repos, humans/agents maintain `IMPLEMENTATION_SUMMARY.md`, `IMPROVEMENT_PLAN.md`, `PLANO_V2.md`, or `REQUIREMENTS-BACKLOG.md` *alongside* `.ai-memory/`, creating dual-write fatigue because humans rarely read 500+ granular store files while agents rely on `.ai-memory/`. Generating a clean human-facing `ai-memory digest` / changelog view (and an optional static HTML memory browser `ai-memory view`) lets one source of truth serve both audiences.
3. **Cross-Project Ecosystem Memory & Active Global Memory:**
   `Controle-gastos` ↔ `notification-droid` prove that real apps share contracts across sibling repos (`Generic v1` webhook, Pix templates, reconciliation rules), while `%APPDATA%/memory-fabric/global/directives.md` is missing on disk (`0/5` projects). Supporting `related_repos` in `.ai-memory/config.toml` (read-only cross-repo search + `repo:` verification) and an ergonomic `ai-memory global init` unlocks cross-project memory without abandoning local-first Markdown.
4. **Preventing Memory Sprawl by Design:**
   - **Cold-start steering bootstrap (`ai-memory bootstrap`):** Draft `framework-rules.md` and `ubiquitous-language.md` from `README.md`, manifests (`pyproject.toml`, `package.json`, `build.gradle.kts`), and directory layout so new repos (`Controle-gastos`, `notification-droid`) do not waste always-on tokens on empty templates.
   - **Singleton `handoff` role + decay:** Auto-supersede prior `next-session-*` notes in the same lane/category, and stop defaulting ephemeral progress notes to `priority: high`.
   - **Out-of-store review queue:** Store pending contradiction/prose reviews in `.ai-memory/evals/reviews.json` rather than `memory-store/reviews/*.md` so unreviewed items never poison maps or trigger self-referential contradictions.

---

## 7. What Is Most Important Right Now (Priority Roadmap)

```mermaid
flowchart LR
    P0["Phase 0: Reconcile Git & .venv (v1.5.0)"] --> P1["Phase 1 (P0): Stop Active Harm<br/>• Fix context.py infinite loop<br/>• Fix security.py path redaction<br/>• Fix verify.py store_ref/URI/stale-line + --check<br/>• Isolate pytest/bench from Field Diary"]
    P1 --> P2["Phase 2 (P1): High-Signal & Fast Recall<br/>• Drop store/index from startup maps<br/>• Fix head-of-line break & strip YAML hashes<br/>• Cache semantic embeddings in index.db<br/>• Optimize _sentence_search_probe<br/>• Task-aware Turn-1 + files_open boost"]
    P2 --> P3["Phase 3 (P2): Fleet Hygiene & Hooks<br/>• Auto sync-agents on init + marker patch<br/>• Windows-safe Cursor hooks + upgrade-workspace<br/>• Out-of-store review queue + fix doctor noise<br/>• Roll out fixes to 4 audited projects"]
    P3 --> P4["Phase 4 (P3): Strategic Growth<br/>• ai-memory bootstrap steering<br/>• Sister repos & global memory<br/>• Human digest/viewer & MCP 2.0"]
```

**Why this exact order:**
1. **P0 first** because `eval` literally hangs on `search-sermons`, `security.py` silently mutates file paths, and `verify` suppresses valid memories — fixing these restores basic safety and unblocks testing across the fleet.
2. **P1 second** because startup context (`store/index` eviction + YAML bloat) and Turn-1 blind dumps govern the recall quality of *every single agent session* across all projects, while embedding caching eliminates multi-second CPU stalls.
3. **P2 third** to bring all 5 existing repositories up to a clean baseline (`sync-agents`, Windows hooks, clean `doctor`/`review` queues) with one repeatable rollout workflow.
4. **P3 fourth** to expand Memory Fabric's value for humans and multi-repo architectures once the core read/write/verify loop is rock-solid.

---

*See the concrete implementation plan in [`docs/improvement-plan-2026-12.md`](file:///c:/Users/rafael/Projetos/agentic-memory/docs/improvement-plan-2026-12.md).*
