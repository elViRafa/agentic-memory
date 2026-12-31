---
store_path: failures/memory-evaluation-reported-skipped-7fdc4b7d4b
title: "Memory evaluation reported skipped-only citations as evidence_all_resolved and p"
summary: "Memory evaluation reported skipped-only citations as evidence_all_resolved and passed a broken citation at 100 while blocking 31/149 high-priority notes"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-24T10:56:41-03:00"
valid_from: "2026-12-24T10:56:41-03:00"
occurrences: 1
error_signature: "memory evaluation reported skipped-only citations as evidence_all_resolved and passed a broken citation at <n> while blocking <n><path> high-priority notes."
---

## Occurrence 1 — 2026-12-24T10:56:41-03:00

**Error:**
Memory evaluation reported skipped-only citations as evidence_all_resolved and passed a broken citation at 100 while blocking 31/149 high-priority notes.

**Fix:**
In codex/p1-explain-eval, count outcomes per reference, require complete verification for evidence_all_resolved, report missing retrieval fixtures as untested and compute blocking reasons independently of score. Broken citations and failed required retrieval cases always block. Count-only priority inflation is advisory unless strict_priority_count is set.
