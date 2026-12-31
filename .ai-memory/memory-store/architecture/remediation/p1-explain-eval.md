---
store_path: architecture/remediation/p1-explain-eval
title: "P1 evaluation gate and coverage contract"
summary: "Isolated worktree agentic-memory-p1-eval, branch codex/p1-explain-eval at 19cd09c, includes byte-identical copies of both uncommitted P0 files"
priority: medium
tags: [evaluation, coverage, field-audit]
schema_version: 1.3
last_updated: "2026-12-24T11:25:12-03:00"
valid_from: "2026-12-24T11:01:35-03:00"
---

Isolated worktree agentic-memory-p1-eval, branch codex/p1-explain-eval at 19cd09c, includes byte-identical copies of both uncommitted P0 files. P1 changes are local to this worktree. User chose to always block confirmed broken citations. Required retrieval failures block independently of score. The 50% high priority rule for 8+ notes stays blocking. 24+ alone is advisory unless --strict-priority-count or MCP strict_priority_count=true. CLI and MCP retain existing fields plus blocking_reasons, advisories and coverage. Missing usable fixtures are untested. Installed 1.8.1 Windows CLI and stdio MCP matched for synthetic 31/149 and 47-note cases. Default results 100/pass and 100/fail respectively, strict 100/fail for both. After adding 12 further regression cases in tests/test_eval_outcomes.py, the latest isolated build passed 27 focused tests and the full suite passed 657 with 3 skipped, 276 subtests passed and one Pydantic lifespan warning. The skips were two Windows symlink tests and the opt-in Codex CLI. Ruff and git diff --check passed.
