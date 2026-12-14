---
store_path: failures/cursor-native-migration-rejected-cc32397955
title: "Cursor native migration rejected stale generated rules after a steering change"
summary: "Cursor native migration rejected stale generated rules after a steering change"
priority: medium
tags: [failure, fix, hybrid-delivery, sync-agents]
schema_version: 1.3
last_updated: "2026-12-14T07:40:52-03:00"
valid_from: "2026-12-14T07:40:52-03:00"
occurrences: 1
error_signature: "cursor native migration rejected stale generated rules after a steering change"
---

## Occurrence 1 — 2026-12-14T07:40:52-03:00

**Error:**
Cursor native migration rejected stale generated rules after a steering change

**Fix:**
Compare the old Cursor directives with the last managed AGENTS.md directives as proof of generation. Customized files still block migration.
