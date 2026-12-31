---
store_path: architecture/remediation/field-audit-p0-p1-handoff
title: "Field audit handoff from Dream aging to evaluation"
summary: "The prevention-only Dream fix is in C:/Users/rafael/Projetos/agentic-memory-p0-aging on codex/dream-p0-aging, based on 19cd09c (1.8.1)"
priority: low
tags: [dream, review, evidence, evaluation, field-audit]
schema_version: 1.3
last_updated: "2026-12-24T10:43:06-03:00"
valid_from: "2026-12-24T10:43:06-03:00"
role: handoff
superseded_by: architecture/remediation/p1-read-budget-handoff
closed_at: "2026-12-24T11:25:12-03:00"
close_kind: update
---

## P0 implementation and verification

The prevention-only Dream fix is in C:/Users/rafael/Projetos/agentic-memory-p0-aging on codex/dream-p0-aging, based on 19cd09c (1.8.1). At handoff, src/memory_fabric/storage/_dream_lifecycle.py and tests/test_outdated_memory.py were modified and uncommitted. The original checkout has existing local edits to preserve.

Dream stamps stale only when normalized review_status is blank and the note meets the existing age, role and successor conditions. Existing stale cleanup stays in place. Explicit review decisions and verifier markers survive. The patch does not infer earlier statuses for records already marked stale. No schema change or historical repair.

Regression tests reproduced the bug before the patch. They cover days 29, 30 and 31, standing and non-standing roles, successor links, tagless pending, broken evidence and settled reviews. Two Dream applies on disposable notes preserved queue and search behavior, then rollback restored original note bytes. Focused suite: 32 passed. Full suite: 631 passed, 3 skipped, and 273 subtests passed. Skips were two Windows symlink checks and the opt-in Codex CLI test. Ruff and git diff --check passed.

## Next task

P1 is section 2 of docs/field-audit-and-priorities-2026-12-23.md. Recall debt/eval-skipped-evidence-and-gates and debt/december-field-audit-follow-up. Check the current P0 Git state before choosing a baseline and preserve local edits. Plan explicit evaluation blockers, advisory findings and evidence coverage for resolved, broken, skipped and untested outcomes. Missing retrieval fixtures should be reported as untested. The audit proposes an advisory default for the absolute high-priority count with a strict option. Preserve CLI and MCP response compatibility and cover the two 100-point outcomes, skipped-only evidence and critical findings that must survive adding compliant notes. P1 was outlined in a handoff prompt and has not been implemented.
