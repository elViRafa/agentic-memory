---
store_path: failures/malformed-scalar-and-empty-eb4eb35a6b
title: "Malformed scalar and empty citation values cleared a broken evidence exclusion o"
summary: "Malformed scalar and empty citation values cleared a broken evidence exclusion or counted as resolved"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-26T19:56:52-03:00"
valid_from: "2026-12-26T19:56:52-03:00"
occurrences: 1
error_signature: "malformed scalar and empty citation values cleared a broken evidence exclusion or counted as resolved. whitespace-only mcp separators were read as explicit removal."
---

## Occurrence 1 — 2026-12-26T19:56:52-03:00

**Error:**
Malformed scalar and empty citation values cleared a broken evidence exclusion or counted as resolved. Whitespace-only MCP separators were read as explicit removal.

**Fix:**
Treat malformed evidence as untested, preserve prior exclusion through rewrites, reject delimiter-only MCP arguments and require deliberate empty list withdrawal.
