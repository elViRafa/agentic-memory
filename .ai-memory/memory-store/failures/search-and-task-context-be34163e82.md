---
store_path: failures/search-and-task-context-be34163e82
title: "Search and task-context display labels failed direct reads and missing store pat"
summary: "Search and task-context display labels failed direct reads and missing store paths surfaced only an exception"
priority: medium
tags: [failure, field-audit, fix, retrieval]
schema_version: 1.3
last_updated: "2026-12-24T11:44:05-03:00"
valid_from: "2026-12-24T11:44:05-03:00"
occurrences: 1
error_signature: "search and task-context display labels failed direct reads and missing store paths surfaced only an exception."
---

## Occurrence 1 — 2026-12-24T11:44:05-03:00

**Error:**
Search and task-context display labels failed direct reads and missing store paths surfaced only an exception.

**Fix:**
In the isolated P1 section 3 worktree, add verified cwd and store_path fields to granular results. Return memory_store_not_found with at most three explicitly selectable same-project paths. Revalidate retry_from against current suggestions and the requested project. Synthetic installed CLI and stdio MCP reproduced the prior failures and verified a selected retry.
