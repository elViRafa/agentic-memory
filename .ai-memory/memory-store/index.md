---
store_path: index
title: "Memory Store Index"
summary: "Index of all semantic memory store files."
priority: high
tags: [index, memory-store]
schema_version: 1.3
last_updated: "2026-12-05T21:25:45-03:00"
---

# Memory Store Index

Updated by Memory Fabric Dreaming mode `light`.

| Path | Priority | Summary | Key Topics | Tags |
| --- | --- | --- | --- | --- |
| `architecture/agent-rules` | high | Agentic Architecture & Rule Registries | • AGENTS.md: Universal instructions at project root.<br>• .agents/rules/memory-store.md: Core rules formatted for I...<br>• .agents/rules/dreaming.md: Specialized parameter rules fo... | architecture, agents, rules |
| `architecture/core-characteristics` | high | Core Characteristics | • **MCP-Native**: Exposes memory tools through the standard...<br>• **File-First**: Markdown files are the source of truth, i...<br>• **Local-First**: Core reads and writes work offline. | architecture, design, overview, migrated |
| `architecture/decisions/ask-spurgeon-posture-pack` | medium | Field learning from ask-spurgeon (search-sermons) store: live page is `current-posture-*` at medium priority while historical `*next-session*` notes stay high with identical `last_updated` after dream | • Rank `current-posture` / `current-posture-*` and `role: p...<br>• Pin the newest eligible posture file in every context pac...<br>• On posture write and on dream, demote sibling `*next-sess... | ask-spurgeon, ranking, eval, field |
| `architecture/decisions/coding-memory-benchmark` | medium | Coding-memory benchmark (R6-3) | None recorded | benchmark, eval, retrieval |
| `architecture/decisions/contradiction-detection` | high | Live rule: contradiction detection is advisory | • Compare claims (bullets, numbered items, sentences; Markd...<br>• Load up to 150 non-generated store files per top-level ca...<br>• Cap deep claim-pair work per category at `150*149/2` via ... | dreaming, doctor, contradictions, pack |
| `architecture/decisions/cursor-hooks-now-viable` | high | `client_hooks.py` (docstring lines 12-23) and `ROADMAP_CAPTURE_HOOKS.md` 2.1 both record Cursor as **held** because SessionStart context injection had an open upstream bug | • `sessionStart`, `sessionEnd`<br>• `stop` (supports `loop_limit` for follow-up loops)<br>• `preCompact` | cursor, hooks, capture, client-hooks, decision |
| `architecture/decisions/dream-store-sub-index` | high | Dream Store Sub Index | None recorded | dreaming, memory-store, architecture |
| `architecture/decisions/dream-store-subfolders` | high | Details hierarchical memory storage structure using `local/` and `store/` prefixes for accurate path preservation during consolidation. | None recorded | dreaming, memory-store, architecture |
| `architecture/decisions/index-backed-keyword-search` | high | keyword_search ranks the full local corpus from `.ai-memory/private/index.db` with corpus-wide BM25 IDF | None recorded | search, retrieval, index, semantic |
| `architecture/decisions/maps-first-startup` | high | Maps-first startup context is the default | • Why<br>• Escape hatch<br>• Mid-session | adr, retrieval, r1-3 |
| `architecture/decisions/outdated-memory-close-events` | medium | Outdated memory uses close events — project memory entry. | None recorded | architecture, decisions, memory-lifecycle, close, entrenchment |
| `architecture/decisions/truncate-oversized-episodic` | high | Truncate oversized episodic files in combined context | • Context<br>• Decision<br>• Consequences | adr, retrieval, budget, r0-4 |
| `architecture/global-memory` | high | Global Memory | • Windows: `%APPDATA%\memory-fabric\global\`<br>• macOS: `~/Library/Application Support/memory-fabric/global/`<br>• Linux: `$XDG_CONFIG_HOME/memory-fabric/global/` | architecture, design, overview, migrated |
| `architecture/granular-architecture-records` | high | Granular Architecture Records | None recorded | architecture, design, overview, migrated |
| `architecture/grok-support` | high | Grok client support and integration | • Grok Support Added (2026-06-05) | grok, agents, architecture, mcp, docs |
| `architecture/overview` | high | Architecture Overview | None recorded | architecture, design, overview, migrated |
| `architecture/project-memory-layout` | high | Project Memory Layout | None recorded | architecture, design, overview, migrated |
| `architecture/remediation/december-acceptance-closure` | medium | Memory Fabric v1.7.1 shipped from 1d8385c and all five Windows fleet workspaces passed offline Doctor, evidence verification, agent-rule sync, two empty upgrade previews, and no-save eval | None recorded | december-2026, release, acceptance, fleet, provenance |
| `architecture/system-flow-component-boundaries` | high | System Flow & Component Boundaries | None recorded | architecture, design, overview, migrated |
| `architecture/tests/isolated-unit-tests` | low | Contains isolated unit tests for utility functions like frontmatter parsing and security checks, separating them from high-level integration tests. | • Extracted utility tests for frontmatter.py and security.p...<br>• Promoted isolated test cases for token signatures (ghp, A...<br>• Ensured high-level tests remain in test_memory_fabric.py,... | tests, frontmatter, security |
| `debt/capture-quality-defects` | medium | Capture-quality defects: unicode slugs, failure dedup, generic summaries, orphaned review queue | None recorded | capture, slugs, unicode, failures, summaries, review-status, debt |
| `debt/debt-strategy` | low | Debt Strategy | None recorded | debt, risk, map, migrated |
| `debt/dreaming-roadmap` | low | Detailed roadmap and acceptance criteria for the dream_tool's consolidation and agent-assisted rewrite features. | • Current Limitations<br>• Planned Improvements<br>• Acceptance Criteria | debt, roadmap, dreaming, cli |
| `debt/field-pack-precision-2026-09` | medium | Real-usage pack fixes shipped against the search-sermons field store (dogfood 2026-09-21): | • Contradiction pack: index.md frontmatter ≤5 (was 50); ful...<br>• Stale/superseded: review_status + superseded_by in blende...<br>• Eval: must_include/must_exclude pack tasks + contradictio... | field, search-sermons, retrieval, contradictions |
| `debt/field-search-sermons-2026-09` | high | Catalog of memory-fabric defects observed on the search-sermons store (~120 files, diary counts+queries) and closed in this change | • Write / dream<br>• Read / pack / search<br>• Tests | field, search-sermons, retrieval, write-path, doctor |
| `debt/granular-debt-records` | low | Granular Debt Records | None recorded | debt, risk, map, migrated |
| `debt/overview` | low | Debt Overview | None recorded | debt, risk, map, migrated |
| `debt/read-path-retrieval-defects` | high | Read-path retrieval defects verified in code (v1.2.0) | None recorded | retrieval, context, debt, bm25, budget, phase4 |
| `debt/ssh-field-cli-mcp-2026-10` | high | SSH field check saved for follow-up | None recorded | field, ssh, search, mcp, cli |
| `debt/ssh-field-improvement-plan` | high | SSH field improvements shipped in 1.4.3 | • retrieval_quality always probes a sentence of two content...<br>• FastMCP initialize reports memory_fabric.__version__. The...<br>• Templates keep keyword_search_tool first for a sentence. ... | field, ssh, roadmap |
| `decisions/cli-ux` | low | Decisions regarding the ai-memory CLI UX, outputs, and validation rules. | • Status and Doctor Commands<br>• Sync Command<br>• Diagnostic and Evaluation | decisions, cli, ux, commands |
| `decisions/core-storage` | medium | Decisions regarding markdown file storage, staleness, and memory deduplication. | • Staleness<br>• Write Integrity | decisions, storage, core, markdown |
| `decisions/engineering-philosophy` | high | Engineering Philosophy | None recorded | decisions, adr, map, migrated |
| `decisions/field-diary-no-phone-home` | high | An optional **field diary** records what Memory Fabric did (tools, timings, budget composition, role histograms) so real sessions can improve this project | • Pack reads `get_global_root()/diary/events-*.jsonl`, allo...<br>• Analyze reads a pack folder or local diary and scores per... | decisions, privacy, diary, field-pack |
| `decisions/git-integration` | low | Decisions regarding Git hooks and subprocess integrations for memory maintenance. | • Post-Commit Hooks<br>• Ingestion & Subprocesses | decisions, git, hooks, subprocess |
| `decisions/granular-decisions-adr` | high | Granular Decisions (ADR) | None recorded | decisions, adr, map, migrated |
| `decisions/llm-infrastructure` | medium | Decisions regarding LLM providers, retry logic, sanitization, and optimization. | • Providers & Connectivity<br>• Optimization & Caching<br>• Security | decisions, llm, infrastructure, optimization |
| `decisions/merge-conflict-free-memory` | high | Conflict-free memory merges for teams | None recorded | decisions, git, merge, teams |
| `decisions/migrate-llm-names-heuristic-content` | high | Migrate: LLM names chunks, heuristic owns content | None recorded | migration, store-first, llm, design |
| `decisions/overview` | high | Decisions Overview | None recorded | decisions, adr, map, migrated |
| `decisions/token-keyword-search` | high | Keyword search matches content words, not the whole sentence | None recorded | decisions, search, field-diary |
| `episodic/2026-07-07` | low | Episodic Journal — 2026-07-07 | • store-first-v06 | episodic, session-journal |
| `episodic/2026-07-14` | low | Episodic Journal — 2026-07-14 | • v0.8-migration-tooling | episodic, session-journal |
| `episodic/2026-07-29` | low | Episodic Journal — 2026-07-29 | • merge-conflict-free-memory | episodic, session-journal |
| `episodic/2026-08-15` | low | Episodic Journal — 2026-08-15 | • real-usage-remediation-roadmap<br>• real-usage-roadmap-impl<br>• r6-3-r7-3<br>• verify-real-usage-claims | episodic, session-journal |
| `episodic/2026-08-18` | low | Episodic Journal — 2026-08-18 | • verify-release-1.3.0<br>• fix-1.3.1-ci-badge<br>• field-diary-plan-slice-1 | episodic, session-journal |
| `episodic/2026-08-19` | low | Diagnosed the red CI on main after v1.3.0/v1.3.1/v1.4.0 | • fix-1.4.0-ci<br>• publish-1.4.0 | episodic, session-journal |
| `episodic/2026-09-05` | low | Closed the search-sermons field defects in memory-fabric: write-path guards for timestamp summaries, high-priority inflation, and finished *-complete files; query packs that stop spending budget on un | • field-search-sermons-fixes<br>• release-1.4.1 | episodic, session-journal |
| `episodic/2026-09-21` | low | Catalogued documented and code-evident memory-fabric problems across debt, roadmaps, episodic journals, and source limitations for a search report | • problems-catalog-search<br>• field-pack-precision-u1-u5<br>• field-pack-test-plan<br>• commit-push-field-pack<br>• field-pack-usage-smoke | episodic, session-journal |
| `episodic/2026-10-13` | low | Episodic Journal — 2026-10-13 | • token-keyword-search<br>• ssh-field-eval<br>• save-ssh-field-check<br>• ssh-improvement-plan<br>• ssh-plan-grounded<br>• ssh-field-143<br>• fix-suite-env | episodic, session-journal |
| `episodic/2026-10-14` | low | Verified memory-fabric 1.4.4 on PyPI is installable and correct | • verify-pypi-1.4.4 | episodic, session-journal |
| `episodic/2026-11-02` | low | Implemented memory-fabric changes learned from Ask Spurgeon: pin current-posture in every pack, demote historical next-session siblings on write/dream with superseded_by, clear sticky stale, pack stal | • ask-spurgeon-posture-pack<br>• ask-spurgeon-field-verify<br>• diary-pack-analyze | episodic, session-journal |
| `episodic/2026-11-18` | low | Implemented the post-1.4.5 gap plan: index-backed keyword_search (full-corpus BM25, buried-file fixture proves scan-cap miss flips to hit), optional semantic extra with injectable embedder, diary anal | • gap-search-index<br>• obsolete-memory-analysis<br>• heuristic-contradiction-handoff<br>• heuristic-contradiction-upgrade<br>• outdated-memory-close-events<br>• release-1.4.6 | episodic, session-journal |
| `episodic/2026-11-21` | low | Verified Memory Fabric Ops Agensi skill pack v1.0.0 publish readiness against engine 1.4.6 | • agensi-publish-ready-check<br>• agensi-blockers-fixed | episodic, session-journal |
| `episodic/2026-11-23` | low | Committed and pushed Agensi readiness pin updates: agentic-memory 51fdba3 (companion matrix + episodic journals) and memory-fabric-ops be9b767 (tested_version 1.4.6 + LISTING) | • agensi-pin-push<br>• agensi-submit-pending | episodic, session-journal |
| `episodic/2026-12-06` | low | Recorded the verified v1.7.1 fleet closure and the two regressions found during December acceptance | • december-acceptance-closeout | episodic, session-journal |
| `failures/a-metadata-only-memory-308ad58b9b` | medium | A metadata-only Memory Fabric append that lowered a historical note's priority cleared its pre-existing stale review status | • Occurrence 1 — 2026-12-05T20:48:38-03:00 | december-2026, failure, fix, lifecycle, store |
| `failures/eval-metadata-quality-failed-975527f4fa` | medium | eval metadata_quality failed every memory-store file with <stem>_section_missing | • Occurrence 1 — 2026-07-13T21:32:03-04:00 | drift, eval, failure, fix, store-first |
| `failures/merged-generated-map-carried-193c800971` | medium | Merged generated map carried a body_hash that could not match its own body on Wi | • Occurrence 1 — 2026-07-29T18:23:25+00:00 | ci, failure, fix, line-endings, merge-driver, windows |
| `failures/offline-doctor-classified-historical-b8fb0ab571` | medium | Offline Doctor classified historical run instructions such as 'do not use this receipt as the current adapter pointer' as ADRs under a diary prefix | • Occurrence 1 — 2026-12-05T20:48:38-03:00 | adr, december-2026, doctor, failure, fix |
| `failures/tests-path-budgethonestytests-test-5da40f3ecd` | medium | tests/test_retrieval.py BudgetHonestyTests.test_compact_omission_line_not_per_section_placeholders failed on Windows: AssertionError 'more sections omitted' not found in combined context text, while o | • Occurrence 1 — 2026-08-18T20:21:04-04:00 | budget, ci, failure, fix, omission, retrieval, windows |
| `failures/tests-path-diaryconsenttests-test-d9162d57b5` | medium | tests/test_diary.py DiaryConsentTests.test_approve_writes_diary_json_under_home and test_status_reports_off_by_default failed on macOS and Windows: AssertionError False is not true / 'C:\Users\RUNNER~ | • Occurrence 1 — 2026-08-18T20:21:04-04:00 | ci, diary, failure, fix, macos, paths, windows |
| `features/mcp-resources` | high | MCP Resources: Automatic Context Delivery | • Resources registered<br>• URL encoding<br>• Graceful degradation<br>• InitResult.resource_uris<br>• Client compatibility<br>• Files changed | mcp, resources, auto-fetch, context |
| `rules/mcp-agent-instructions` | high | Crucial instructions for AI Agents interacting with the Memory Fabric via MCP Server tools. | None recorded | rules, agents, mcp, tools |
| `schemas/cli-contracts` | medium | TypedDict contracts governing the CLI diagnostic, status, and dreaming commands. | • Diagnostic & Status<br>• Dreaming & Maintenance | schemas, contracts, cli, dreaming |
| `schemas/design-philosophy` | high | Design Philosophy | None recorded | schemas, contracts, map, migrated |
| `schemas/eval-contracts` | low | TypedDict contracts governing the memory and dreaming evaluation results. | None recorded | schemas, contracts, eval |
| `schemas/frontmatter` | high | Schema definition for the YAML frontmatter used across Memory Fabric markdown files. | None recorded | schemas, frontmatter, yaml |
| `schemas/granular-contracts` | high | Granular Contracts | None recorded | schemas, contracts, map, migrated |
| `schemas/mcp-contracts` | high | TypedDict contracts governing the MCP Server tool requests and JSON-RPC responses. | • Context & Initialization<br>• Search & Write Operations | schemas, contracts, mcp, typeddict |
| `schemas/overview` | high | Schemas Overview | None recorded | schemas, contracts, map, migrated |
