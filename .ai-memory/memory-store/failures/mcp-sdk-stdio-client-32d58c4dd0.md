---
store_path: failures/mcp-sdk-stdio-client-32d58c4dd0
title: "MCP SDK stdio client drops MEMORY_FABRIC_DIARY and MEMORY_FABRIC_HOME from inher"
summary: "MCP SDK stdio client drops MEMORY_FABRIC_DIARY and MEMORY_FABRIC_HOME from inherited env, so disposable transport tests recorded Field Diary events in the real user diary"
priority: medium
tags: [diary, failure, fix, mcp, pytest, windows]
schema_version: 1.3
last_updated: "2026-12-04T15:54:26-03:00"
valid_from: "2026-12-04T15:54:26-03:00"
occurrences: 1
error_signature: "mcp sdk stdio client drops memory_fabric_diary and memory_fabric_home from inherited env, so disposable transport tests recorded field diary events in the real user diary."
---

## Occurrence 1 — 2026-12-04T15:54:26-03:00

**Error:**
MCP SDK stdio client drops MEMORY_FABRIC_DIARY and MEMORY_FABRIC_HOME from inherited env, so disposable transport tests recorded Field Diary events in the real user diary.

**Fix:**
Pass both variables explicitly in StdioServerParameters.env. Give diary consent tests a per-test global home. Removed the 29 records attributable to the early Phase 4 diagnostics and verified that other diary rows were retained byte-for-byte.
