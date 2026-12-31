---
store_path: architecture/remediation/p1-read-budget-handoff
title: "Next session — P1 section 3 missing reads and budget recovery"
summary: "Next planned work is section 3 of docs/field-audit-and-priorities-2026-12-23.md"
priority: low
tags: [field-audit, retrieval, budget, handoff]
schema_version: 1.3
last_updated: "2026-12-24T11:25:12-03:00"
valid_from: "2026-12-24T11:25:12-03:00"
role: handoff
superseded_by: architecture/remediation/p1-bilingual-handoff
closed_at: "2026-12-25T17:01:23-03:00"
close_kind: update
---

Next planned work is section 3 of docs/field-audit-and-priorities-2026-12-23.md. Start with $plan:plan. Read architecture/remediation/p1-explain-eval and debt/december-field-audit-follow-up. Rechecked codex/p1-explain-eval in C:\Users\rafael\Projetos\agentic-memory-p1-eval at 19cd09c. P0 and P1 section 2 changes remain uncommitted, including untracked tests/test_eval_outcomes.py. A branch checkout alone will omit them. Recheck Git, carry the complete changes into a fresh isolated worktree and verify before patching. Preserve existing edits and sibling repositories.

Reproduce missing reads and budget limits on disposable data. Add canonical store_path and repository identity without changing display labels. Test search and task-context round trips. Return stable missing-read errors and up to three same-project suggestions requiring explicit selection. Never silently redirect writes or cross repository boundaries. Distinguish genuine misses from insufficient budget, report mandatory steering cost and a suggested retry budget. Test retries at 700, 900 and 4000 tokens. Keep diagnostics counts-only without raw paths or queries. Verify CLI and MCP compatibility, focused tests then full suite using a matching isolated installed build. Section 4 bilingual fixtures and P2 maintenance remain separate. No release or push planned.
