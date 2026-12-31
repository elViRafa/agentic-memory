---
store_path: failures/numeric-contradiction-detection-treated-24066d4968
title: "Numeric contradiction detection treated Python and MCP versions and model parame"
summary: "Numeric contradiction detection treated Python and MCP versions and model parameter suffixes as measurements, then compared the same percentage label across different measurement contexts"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-05T19:59:22-03:00"
valid_from: "2026-12-05T19:59:22-03:00"
occurrences: 1
error_signature: "numeric contradiction detection treated python and mcp versions and model parameter suffixes as measurements, then compared the same percentage label across different measurement contexts."
---

## Occurrence 1 — 2026-12-05T19:59:22-03:00

**Error:**
Numeric contradiction detection treated Python and MCP versions and model parameter suffixes as measurements, then compared the same percentage label across different measurement contexts.

**Fix:**
Keep version fragments, identifiers, and unrelated operands out of numeric measurements. Parse adjacent units and require shared measurement context. Verified explicit percent and TTL conflicts still surface.
