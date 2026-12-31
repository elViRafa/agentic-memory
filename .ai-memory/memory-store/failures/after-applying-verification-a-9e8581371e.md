---
store_path: failures/after-applying-verification-a-9e8581371e
title: "After applying verification, a stale generated map repeated rejected claims unti"
summary: "After applying verification, a stale generated map repeated rejected claims until rebuild"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-26T19:56:52-03:00"
valid_from: "2026-12-26T19:56:52-03:00"
occurrences: 1
error_signature: "after applying verification, a stale generated map repeated rejected claims until rebuild. closed bodies escaped via compiled full startup and failed steering was exposed."
---

## Occurrence 1 — 2026-12-26T19:56:52-03:00

**Error:**
After applying verification, a stale generated map repeated rejected claims until rebuild. Closed bodies escaped via compiled full startup and failed steering was exposed.

**Fix:**
Invalidate existing dependent views when applying new marks and clear that flag at rebuild. Reload mandatory steering with safe closed stubs and render only successor pointers for superseded compiled bodies. Regression covered preview, repeated apply and direct reads.
