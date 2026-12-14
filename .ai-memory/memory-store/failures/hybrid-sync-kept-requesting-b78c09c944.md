---
store_path: failures/hybrid-sync-kept-requesting-b78c09c944
title: "Hybrid sync kept requesting review for an existing AGENTS.md import"
summary: "Hybrid sync kept requesting review for an existing AGENTS.md import"
priority: medium
tags: [failure, fix, hybrid-delivery, sync-agents]
schema_version: 1.3
last_updated: "2026-12-14T07:40:52-03:00"
valid_from: "2026-12-14T07:40:52-03:00"
occurrences: 1
error_signature: "hybrid sync kept requesting review for an existing agents.md import"
---

## Occurrence 1 — 2026-12-14T07:40:52-03:00

**Error:**
Hybrid sync kept requesting review for an existing AGENTS.md import

**Fix:**
Compare the parsed filename without @. Normal sync requests review only when handwritten root rules would reach a new client.
