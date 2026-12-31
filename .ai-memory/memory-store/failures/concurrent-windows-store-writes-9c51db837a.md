---
store_path: failures/concurrent-windows-store-writes-9c51db837a
title: "Concurrent Windows store writes falsely raised Store path crosses a filesystem l"
summary: "Concurrent Windows store writes falsely raised Store path crosses a filesystem link when the new recovery guard compared resolved paths during file creation"
priority: medium
tags: [concurrency, failure, fix, retrieval, windows]
schema_version: 1.3
last_updated: "2026-12-24T11:53:05-03:00"
valid_from: "2026-12-24T11:53:05-03:00"
occurrences: 1
error_signature: "concurrent windows store writes falsely raised store path crosses a filesystem link when the new recovery guard compared resolved paths during file creation."
---

## Occurrence 1 — 2026-12-24T11:53:05-03:00

**Error:**
Concurrent Windows store writes falsely raised Store path crosses a filesystem link when the new recovery guard compared resolved paths during file creation.

**Fix:**
Inspect each component below the configured memory root with lstat and reject actual symlinks and Windows junctions. Permit creation under a checked parent. The three previously failing process, handoff and threaded writer tests all passed on five consecutive runs with an installed build.
