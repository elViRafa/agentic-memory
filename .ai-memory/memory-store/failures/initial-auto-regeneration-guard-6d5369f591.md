---
store_path: failures/initial-auto-regeneration-guard-6d5369f591
title: "Initial auto-regeneration guard treated untouched generated starter templates wi"
summary: "Initial auto-regeneration guard treated untouched generated starter templates with no recorded body hash as manual edits, preventing the first map refresh"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T18:05:01-03:00"
valid_from: "2026-12-27T18:05:01-03:00"
occurrences: 1
error_signature: "initial auto-regeneration guard treated untouched generated starter templates with no recorded body hash as manual edits, preventing the first map refresh."
---

## Occurrence 1 — 2026-12-27T18:05:01-03:00

**Error:**
Initial auto-regeneration guard treated untouched generated starter templates with no recorded body hash as manual edits, preventing the first map refresh.

**Fix:**
Recognize starter placeholders before checking generated body hashes. The unchanged first-write regression and 39 additional tests passed.
