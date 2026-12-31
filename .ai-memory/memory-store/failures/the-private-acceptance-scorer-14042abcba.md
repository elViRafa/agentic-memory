---
store_path: failures/the-private-acceptance-scorer-14042abcba
title: "The private acceptance scorer passed duplicated hits, mismatched passage keys, n"
summary: "The private acceptance scorer passed duplicated hits, mismatched passage keys, non-string text, missing counts and a reported backend mismatch"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T18:01:25-03:00"
valid_from: "2026-12-27T18:01:25-03:00"
occurrences: 1
error_signature: "the private acceptance scorer passed duplicated hits, mismatched passage keys, non-string text, missing counts and a reported backend mismatch. the kit could omit ambiguity entirely."
---

## Occurrence 1 — 2026-12-27T18:01:25-03:00

**Error:**
The private acceptance scorer passed duplicated hits, mismatched passage keys, non-string text, missing counts and a reported backend mismatch. The kit could omit ambiguity entirely.

**Fix:**
Hardened the private copy with complete export and independent answer checks, count and backend reconciliation, typed text and unique keys, paired target and supplement checks and mandatory ambiguity. Toy retests reject structural errors. Human review remains required for meaning and omitted observations.
