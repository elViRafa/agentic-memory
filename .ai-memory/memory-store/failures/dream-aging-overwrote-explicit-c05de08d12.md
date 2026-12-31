---
store_path: failures/dream-aging-overwrote-explicit-c05de08d12
title: "Dream aging overwrote explicit review_status on non-standing notes older than 30"
summary: "Dream aging overwrote explicit review_status on non-standing notes older than 30 days, hiding tagless pending items, reopening settled tagged items and masking broken-evidence"
priority: medium
tags: [dream, evidence, failure, fix, review]
schema_version: 1.3
last_updated: "2026-12-23T17:07:27-03:00"
valid_from: "2026-12-23T17:07:27-03:00"
occurrences: 1
error_signature: "dream aging overwrote explicit review_status on non-standing notes older than <n> days, hiding tagless pending items, reopening settled tagged items and masking broken-evidence."
---

## Occurrence 1 — 2026-12-23T17:07:27-03:00

**Error:**
Dream aging overwrote explicit review_status on non-standing notes older than 30 days, hiding tagless pending items, reopening settled tagged items and masking broken-evidence.

**Fix:**
In codex/dream-p0-aging based on 19cd09c, _update_candidate_lifecycle stamps stale only when normalized review_status is blank. Retain age-only cleanup and successor checks. Reproduced before patch and verified two candidate and Dream passes, queue, search and rollback in tests/test_outdated_memory.py. No recovery of previous status from stale.
