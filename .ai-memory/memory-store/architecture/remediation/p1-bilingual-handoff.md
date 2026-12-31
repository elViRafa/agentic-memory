---
store_path: architecture/remediation/p1-bilingual-handoff
title: "Resume P1 section 4 before checkpointing bilingual recall"
summary: "Confirmed codex/p1-read-budget clean at 57c535ed88aecbbd35c9f8a3256842446dfd3b5a"
priority: medium
tags: [handoff, remediation, bilingual, field-audit]
schema_version: 1.3
last_updated: "2026-12-25T17:01:23-03:00"
valid_from: "2026-12-25T17:01:23-03:00"
role: handoff
---

Confirmed codex/p1-read-budget clean at 57c535ed88aecbbd35c9f8a3256842446dfd3b5a. Sibling worktree agentic-memory-p1-bilingual on codex/p1-bilingual-recall has same HEAD. Implementation is uncommitted. Modified src/memory_fabric/storage/search.py plus untracked docs/bilingual-recall.md, tests/bilingual.csv and tests/test_bilingual.py. Stay in that worktree. A branch checkout loses the changes. Preserve all unrelated work. Recall architecture/remediation/p1-bilingual-recall for results and review packet location. Read audit in original checkout.
Recommended next task is independent review, held-out question testing, then local checkpoint once verified. Inspect regex fallback cost and candidate cap, accent handling, ambiguous queries, precision, lifecycle, linked isolation, and actual delivered passages. Existing tags account for gains on both builds. Three additional PT phrases in the external proposal differ from synthetic CSV because actual source language differed. Synthetic Pix replacement is not an approved field successor. Leave original broken citation and stale search-sermons retrieval_case_2 open unless current evidence establishes resolution. Do not write sibling stores or auto-install fixtures. No P2, release, push or merge.
Previous isolated install Python 3.14.0 MCP 1.27.2 CLI/import/stdio handshake 1.8.1. Focused 203 passed, full 700 passed, 3 skipped, 277 subtests and one Pydantic warning. Ruff and diff clean. Recheck Git environment error after restoring patched os.environ, use GIT_CONFIG_COUNT=0 only for affected test processes. Verify home and diary isolation. Report synthetic, read-only observations and simulated changes separately.
