---
store_path: failures/mcp-sdk-n-x-faaa731e7f
title: "MCP SDK 2.x returned Unknown resource for Memory Fabric resource URIs carrying a"
summary: "MCP SDK 2.x returned Unknown resource for Memory Fabric resource URIs carrying a percent-encoded absolute project path, despite valid resource registration"
priority: medium
tags: [compatibility, failure, fix, mcp, resources, sdk]
schema_version: 1.3
last_updated: "2026-12-04T15:54:26-03:00"
valid_from: "2026-12-04T15:54:26-03:00"
occurrences: 1
error_signature: "mcp sdk <n>.x returned unknown resource for memory fabric resource uris carrying a percent-encoded absolute project path, despite valid resource registration."
---

## Occurrence 1 — 2026-12-04T15:54:26-03:00

**Error:**
MCP SDK 2.x returned Unknown resource for Memory Fabric resource URIs carrying a percent-encoded absolute project path, despite valid resource registration.

**Fix:**
Use the published ResourceSecurity policy on the two workspace URI resources to permit absolute paths while keeping traversal and NUL checks. SDK 2.x already decodes URI template variables, so decode only in v1 sessions and on direct calls. Verify stdio and SSE against each published supported line.
