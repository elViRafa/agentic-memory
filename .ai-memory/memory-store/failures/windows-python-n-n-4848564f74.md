---
store_path: failures/windows-python-n-n-4848564f74
title: "Windows Python 3.14 semantic fallback test compared separate searches, and the w"
summary: "Windows Python 3.14 semantic fallback test compared separate searches, and the wall-clock recency weight crossed a sixth-decimal score rounding boundary"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-05T20:07:18-03:00"
valid_from: "2026-12-05T20:07:18-03:00"
occurrences: 1
error_signature: "windows python <n>.<n> semantic fallback test compared separate searches, and the wall-clock recency weight crossed a sixth-decimal score rounding boundary."
---

## Occurrence 1 — 2026-12-05T20:07:18-03:00

**Error:**
Windows Python 3.14 semantic fallback test compared separate searches, and the wall-clock recency weight crossed a sixth-decimal score rounding boundary.

**Fix:**
Hold recency weighting constant in the semantic cache tests so equality checks isolate cache reuse and lexical fallback. The production score calculation is unchanged.
