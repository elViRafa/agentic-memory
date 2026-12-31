---
store_path: failures/a-metadata-only-directive-a8fe4ad88c
title: "A metadata-only directive append left context enabled. Older full caches could p"
summary: "A metadata-only directive append left context enabled"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T17:59:26-03:00"
valid_from: "2026-12-27T17:59:26-03:00"
occurrences: 1
error_signature: "a metadata-only directive append left context enabled. older full caches could put a disabled directive back. automatic map regeneration wrote through a hard link."
---

## Occurrence 1 — 2026-12-27T17:59:26-03:00

**Error:**
A metadata-only directive append left context enabled. Older full caches could put a disabled directive back. Automatic map regeneration wrote through a hard link.

**Fix:**
Persist metadata-only flat appends, honor live steering routes on cache hits, decline cache use on unsafe traversal, and check generated map and folding destinations before writes. Forced cache, Windows link and partial write tests passed.
