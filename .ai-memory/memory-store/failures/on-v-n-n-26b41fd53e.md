---
store_path: failures/on-v-n-n-26b41fd53e
title: "On v1.7.0, warm real FastEmbed queries intermittently exceeded 100 ms on the 500"
summary: "On v1.7.0, warm real FastEmbed queries intermittently exceeded 100 ms on the 500-note fixture"
priority: medium
tags: [december-2026, failure, fix, performance]
schema_version: 1.3
last_updated: "2026-12-05T16:18:31-03:00"
valid_from: "2026-12-05T16:18:31-03:00"
occurrences: 1
error_signature: "on v<n>.<n>.<n>, warm real fastembed queries intermittently exceeded <n> ms on the <n>-note fixture. the warm path decoded and recomputed norms for each packed sqlite vector."
---

## Occurrence 1 — 2026-12-05T16:18:31-03:00

**Error:**
On v1.7.0, warm real FastEmbed queries intermittently exceeded 100 ms on the 500-note fixture. The warm path decoded and recomputed norms for each packed SQLite vector.

**Fix:**
The December acceptance candidate caches validated decoded vectors and norms using immutable packed bytes and dimensions. SQLite model, path, and content hash checks still run per query. All 80 warm injected and real samples on Python 3.13.14 and 3.14.0 met the target.
