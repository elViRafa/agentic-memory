---
store_path: failures/re-running-applied-verification-04c88e0f83
title: "Re-running applied verification after an interruption did not invalidate an olde"
summary: "Re-running applied verification after an interruption did not invalidate an older category map once the source was marked, so the rejected claim remained visible"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T17:57:35-03:00"
valid_from: "2026-12-27T17:57:35-03:00"
occurrences: 1
error_signature: "re-running applied verification after an interruption did not invalidate an older category map once the source was marked, so the rejected claim remained visible."
---

## Occurrence 1 — 2026-12-27T17:57:35-03:00

**Error:**
Re-running applied verification after an interruption did not invalidate an older category map once the source was marked, so the rejected claim remained visible.

**Fix:**
Revisit excluded notes during apply, check category fingerprints and index freshness, and use sibling temporary replacement so an interrupted individual write preserves the previous file. Repeated apply and rebuild tests passed. Mixed-version writers remain unsupported.
