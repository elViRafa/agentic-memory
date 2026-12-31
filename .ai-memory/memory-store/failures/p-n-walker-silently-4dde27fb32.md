---
store_path: failures/p-n-walker-silently-4dde27fb32
title: "P1 walker silently skipped unreadable subtrees, index pruned valid cached rows a"
summary: "P1 walker silently skipped unreadable subtrees, index pruned valid cached rows and could index a hard link swapped after enumeration"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T17:55:34-03:00"
valid_from: "2026-12-27T17:55:34-03:00"
occurrences: 1
error_signature: "p<n> walker silently skipped unreadable subtrees, index pruned valid cached rows and could index a hard link swapped after enumeration. mixed-case reserved files escaped windows filtering."
---

## Occurrence 1 — 2026-12-27T17:55:34-03:00

**Error:**
P1 walker silently skipped unreadable subtrees, index pruned valid cached rows and could index a hard link swapped after enumeration. Mixed-case reserved files escaped Windows filtering.

**Fix:**
In p1-acceptance report traversal errors to verification, abort incomplete SQLite sync before committing deletions, recheck changed files and DB paths and compare reserved names using Windows path semantics. Three focused synthetic regressions passed.
