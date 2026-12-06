---
store_path: failures/a-metadata-only-memory-308ad58b9b
title: "A metadata-only Memory Fabric append that lowered a historical note's priority c"
summary: "A metadata-only Memory Fabric append that lowered a historical note's priority cleared its pre-existing stale review status"
priority: medium
tags: [december-2026, failure, fix, lifecycle, store]
schema_version: 1.3
valid_from: "2026-12-05T20:48:38-03:00"
occurrences: 1
error_signature: "a metadata-only memory fabric append that lowered a historical note's priority cleared its pre-existing stale review status."
last_updated: "2026-12-05T21:24:32-03:00"
---

## Occurrence 1 — 2026-12-05T20:48:38-03:00

**Error:**
A metadata-only Memory Fabric append that lowered a historical note's priority cleared its pre-existing stale review status.

**Fix:**
Preserve the stale review marker on metadata-only appends while retaining ordinary invalidation on a body rewrite. A regression compares the stored body and review marker after a priority-only append.
