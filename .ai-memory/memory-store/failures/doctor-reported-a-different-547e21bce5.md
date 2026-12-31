---
store_path: failures/doctor-reported-a-different-547e21bce5
title: "Doctor reported a different PATH installation when uv copied the same ai-memory "
summary: "Doctor reported a different PATH installation when uv copied the same ai-memory Windows launcher into its shims directory"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-05T19:59:22-03:00"
valid_from: "2026-12-05T19:59:22-03:00"
occurrences: 1
error_signature: "doctor reported a different path installation when uv copied the same ai-memory windows launcher into its shims directory."
---

## Occurrence 1 — 2026-12-05T19:59:22-03:00

**Error:**
Doctor reported a different PATH installation when uv copied the same ai-memory Windows launcher into its shims directory.

**Fix:**
Compare the on-PATH launcher to the running environment console entry point by bytes before reporting installation drift. Verified a genuinely different launcher still warns.
