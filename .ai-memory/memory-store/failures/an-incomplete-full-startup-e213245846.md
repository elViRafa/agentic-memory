---
store_path: failures/an-incomplete-full-startup-e213245846
title: "An incomplete full startup cache could suppress mandatory live steering, and a l"
summary: "An incomplete full startup cache could suppress mandatory live steering, and a legacy review test expected that omission"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-26T20:05:51-03:00"
valid_from: "2026-12-26T20:05:51-03:00"
occurrences: 1
error_signature: "an incomplete full startup cache could suppress mandatory live steering, and a legacy review test expected that omission."
---

## Occurrence 1 — 2026-12-26T20:05:51-03:00

**Error:**
An incomplete full startup cache could suppress mandatory live steering, and a legacy review test expected that omission.

**Fix:**
Reload steering on cache hits, record its cost and suppress duplicate headers. The legacy regression now requires both live directives plus the cached index and still excludes review text.
