---
store_path: failures/sync-agents-check-omitted-902c45d70a
title: "sync-agents --check omitted customized generated files from would_change when re"
summary: "sync-agents --check omitted customized generated files from would_change when refusing an unsafe migration"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-10T20:38:31-03:00"
valid_from: "2026-12-10T20:38:31-03:00"
occurrences: 1
error_signature: "sync-agents --check omitted customized generated files from would_change when refusing an unsafe migration."
---

## Occurrence 1 — 2026-12-10T20:38:31-03:00

**Error:**
sync-agents --check omitted customized generated files from would_change when refusing an unsafe migration.

**Fix:**
Include the prospective output in drift reporting and defer the conflict check to the pre-write gate.
