---
store_path: architecture/remediation/p1-acceptance-compatibility
title: "Coordinate upgrades and restore a compatible store baseline"
summary: "All 4 old/new CLI and stdio combinations (19cd09c, 857ee4e and corrected 857ee4e) exposed a pending claim with broken evidence despite reporting 1.8.1"
priority: medium
tags: [p1, acceptance, review]
schema_version: 1.3
last_updated: "2026-12-27T18:12:45-03:00"
valid_from: "2026-12-27T18:12:45-03:00"
---

All 4 old/new CLI and stdio combinations (19cd09c, 857ee4e and corrected 857ee4e) exposed a pending claim with broken evidence despite reporting 1.8.1. Old replacements dropped explicit owner state in 10/10 mixed cases. An older Dream republished copies visible even to newer readers. Use one pinned build for all clients, stop readers and writers, keep complete backups, refresh the derived index, verify and rebuild before resuming. Dream rollback overlays and leaves later entries. No mixed deployment or binary-only downgrade. See the private Compatibility.md for the matrix.
