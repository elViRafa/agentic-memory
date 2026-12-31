---
store_path: failures/cursor-migration-rejected-a-93cb342a05
title: "Cursor migration rejected a stale generated directives file when steering change"
summary: "Cursor migration rejected a stale generated directives file when steering changed before the switch"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-10T20:36:57-03:00"
valid_from: "2026-12-10T20:36:57-03:00"
occurrences: 1
error_signature: "cursor migration rejected a stale generated directives file when steering changed before the switch."
---

## Occurrence 1 — 2026-12-10T20:36:57-03:00

**Error:**
Cursor migration rejected a stale generated directives file when steering changed before the switch.

**Fix:**
Compare retiring files with directives from the previous managed AGENTS.md block. Reject genuinely edited output. Verified with a disposable Codex prompt-input test.
