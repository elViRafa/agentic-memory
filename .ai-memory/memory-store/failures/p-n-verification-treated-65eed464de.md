---
store_path: failures/p-n-verification-treated-65eed464de
title: "P1 verification treated a missing citation field as successful verification. Rep"
summary: "P1 verification treated a missing citation field as successful verification"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T17:56:36-03:00"
valid_from: "2026-12-27T17:56:36-03:00"
occurrences: 1
error_signature: "p<n> verification treated a missing citation field as successful verification. replacing a legacy marked note with no citation field reopened the claim. promotion into retired notes erased owner decisions and omitted the review's citations."
---

## Occurrence 1 — 2026-12-27T17:56:36-03:00

**Error:**
P1 verification treated a missing citation field as successful verification. Replacing a legacy marked note with no citation field reopened the claim. Promotion into retired notes erased owner decisions and omitted the review's citations.

**Fix:**
Keep an exclusion on missing citations, report untested, and distinguish explicit empty-list withdrawal from inherited metadata. Refuse closed, settled or conflicting promotion targets and carry source evidence to the promoted note. Added isolated verification, promotion and withdrawal tests.
