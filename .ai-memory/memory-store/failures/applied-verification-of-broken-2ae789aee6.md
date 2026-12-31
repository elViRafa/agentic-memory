---
store_path: failures/applied-verification-of-broken-2ae789aee6
title: "Applied verification of broken citations left explicitly reviewed notes eligible"
summary: "Applied verification of broken citations left explicitly reviewed notes eligible and rewrites could erase an owner decision"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-26T19:56:51-03:00"
valid_from: "2026-12-26T19:56:51-03:00"
occurrences: 1
error_signature: "applied verification of broken citations left explicitly reviewed notes eligible and rewrites could erase an owner decision. promotion and drop could also remove a broken exclusion."
---

## Occurrence 1 — 2026-12-26T19:56:51-03:00

**Error:**
Applied verification of broken citations left explicitly reviewed notes eligible and rewrites could erase an owner decision. Promotion and drop could also remove a broken exclusion.

**Fix:**
In the independent P1 candidate, keep owner review_status, store evidence_status on conflict, project exclusion on reads, guard promotion and preserve the exclusion on drop. Test indexed, fallback, semantic, suggestions and task reads, then repair and reverify.
