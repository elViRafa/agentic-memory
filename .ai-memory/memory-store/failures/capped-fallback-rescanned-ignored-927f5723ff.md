---
store_path: failures/capped-fallback-rescanned-ignored-927f5723ff
title: "Capped fallback rescanned ignored and junction trees, global hard links reached "
summary: "Capped fallback rescanned ignored and junction trees, global hard links reached results and ripgrep could surface non-Markdown content"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-26T19:58:36-03:00"
valid_from: "2026-12-26T19:58:36-03:00"
occurrences: 1
error_signature: "capped fallback rescanned ignored and junction trees, global hard links reached results and ripgrep could surface non-markdown content."
---

## Occurrence 1 — 2026-12-26T19:58:36-03:00

**Error:**
Capped fallback rescanned ignored and junction trees, global hard links reached results and ripgrep could surface non-Markdown content.

**Fix:**
Share pruned scandir traversal with the index, reuse Python enumeration during recovery, restrict ripgrep to Markdown and check global hard link counts. Synthetic sorted multi-root and Windows junction, large Unicode filename, hard link regressions passed.
