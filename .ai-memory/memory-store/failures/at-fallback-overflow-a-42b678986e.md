---
store_path: failures/at-fallback-overflow-a-42b678986e
title: "At fallback overflow a named exact two-term target could be excluded before BM25"
summary: "At fallback overflow a named exact two-term target could be excluded before BM25 on Python and sorted ripgrep even with non-topical candidates filling the shortlist"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-26T10:31:01-03:00"
valid_from: "2026-12-26T10:31:01-03:00"
occurrences: 1
error_signature: "at fallback overflow a named exact two-term target could be excluded before bm<n> on python and sorted ripgrep even with non-topical candidates filling the shortlist."
---

## Occurrence 1 — 2026-12-26T10:31:01-03:00

**Error:**
At fallback overflow a named exact two-term target could be excluded before BM25 on Python and sorted ripgrep even with non-topical candidates filling the shortlist.

**Fix:**
Candidate on codex/p1-blockers reuses only non-topical slots after cap for current two-term filename matches, bounding additional loads by original pool size. Existing literal priority, identifier and rank rules retained. Body-only displacement remains possible.
