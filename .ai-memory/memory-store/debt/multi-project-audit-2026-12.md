---
store_path: debt/multi-project-audit-2026-12
title: "Multi-Project Audit Findings (2026-12-04)"
summary: "Empirical audit of `agentic-memory` (`v1.5.0` / dirty `1.4.6` working tree) and four downstream workspaces (`search-sermons`, `GamePilgrimProgress`, `Controle-gastos`, `notification-droid`): **863 gra"
priority: low
tags: [audit, bugs, retrieval, fleet, telemetry]
schema_version: 1.3
last_updated: "2026-12-04T08:40:01-03:00"
valid_from: "2026-12-04T08:40:01-03:00"
---

# Multi-Project Audit Findings (2026-12-04)

Empirical audit of `agentic-memory` (`v1.5.0` / dirty `1.4.6` working tree) and four downstream workspaces (`search-sermons`, `GamePilgrimProgress`, `Controle-gastos`, `notification-droid`): **863 granular memories** and **3,952 MCP tool calls** (`< 0.3%` failure rate, `149` failure records).

## Critical Defects Verified in Code (P0)
1. **Infinite CPU loop in `_cap_section_text`** (`src/memory_fabric/storage/context.py:119-135`): `ai-memory eval` hangs indefinitely on `search-sermons` at `max_tokens=80` (`cap=20`) when a summary line is 67–93 chars (81-char fixed point with `"\n\n[truncated]\n"`).
2. **Secret scanner corrupts long paths/URLs** (`src/memory_fabric/security.py:24-66`): `_HIGH_ENTROPY_PATTERN` includes `/`, rewriting relative paths/URLs >= 40 chars into `[REDACTED_SECRET].md`/`.json` (`25+` broken citations in `search-sermons`).
3. **`verify_evidence` suppresses valid memories** (`src/memory_fabric/storage/verify.py:36-161`, `search.py:334`): Cross-memory `store_path` links, `hf://` URIs, `~/` paths, and shifted line numbers (`LevelManager.js:1412`) are marked `broken-evidence` (`mark_broken=True` default, no `--check` flag) and excluded from current search/packs.
4. **Field Diary test pollution**: `pytest` and `bench` runs without `MEMORY_FABRIC_DIARY=0` polluted `%APPDATA%/memory-fabric/diary` with `2,670+` ephemeral `tmp_path` projects (`> 50%` of all `12,443` events).

## High-Impact Retrieval & Fleet Gaps (P1–P2)
- **Startup map crowding**: `store/index` (`memory-store/index.md`) burns 1,000 tokens listing `A–B`, evicting 12–13 domain maps; `_pack_sections` uses `else: break` (head-of-line blocking); `dump_frontmatter` injects internal MD5 hashes into prompt text.
- **Latency**: `_blend_semantic_hits` re-embeds all 500+ notes on CPU per query when `fastembed` is installed; `_sentence_search_probe` takes `12.45s` on `search-sermons` with `SEMANTIC=0`.
- **Blind Turn-1 retrieval**: `read_combined_context_tool` (`474` calls) outnumbers `context_for_task_tool` (`96` calls) ~5-to-1.
- **Review & `doctor` noise**: `promote_review_tool` had `0` calls across all 5 repos while `contradictions.py` re-scans `memory-store/reviews/` and spawns duplicate tickets; `doctor` flags `memory-store/index.md` and `YYYY-MM-DD` slugs falsely; `4/5` repos fail `sync-agents --check`.

Evidence: `docs/analysis-2026-12-multi-project-audit.md`.
