---
store_path: failures/doctor-falsely-reported-mcp-5dbbfb3821
title: "Doctor falsely reported MCP was unavailable on MCP SDK 2.3.0 despite the server "
summary: "Doctor falsely reported MCP was unavailable on MCP SDK 2.3.0 despite the server using MCPServer"
priority: medium
tags: [doctor, failure, fix, mcp]
schema_version: 1.3
last_updated: "2026-12-05T08:18:06-03:00"
valid_from: "2026-12-05T08:18:06-03:00"
occurrences: 1
error_signature: "doctor falsely reported mcp was unavailable on mcp sdk <n>.<n>.<n> despite the server using mcpserver."
---

## Occurrence 1 — 2026-12-05T08:18:06-03:00

**Error:**
Doctor falsely reported MCP was unavailable on MCP SDK 2.3.0 despite the server using MCPServer.

**Fix:**
Reuse SDK detection from memory_fabric._mcp_sdk and distinguish an absent SDK from an import failure. Exercise Doctor through the CLI with the installed SDK.
