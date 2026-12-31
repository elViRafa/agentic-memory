---
store_path: failures/auto-regeneration-erased-manual-6253e7d349
title: "Auto regeneration erased manual edits on an invalidated map, and normal folding "
summary: "Auto regeneration erased manual edits on an invalidated map, and normal folding copied rejected summaries into a searchable review note"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T17:57:02-03:00"
valid_from: "2026-12-27T17:57:02-03:00"
occurrences: 1
error_signature: "auto regeneration erased manual edits on an invalidated map, and normal folding copied rejected summaries into a searchable review note. a store category could replace a same-name custom steering file. root index exposed disabled directives."
---

## Occurrence 1 — 2026-12-27T17:57:02-03:00

**Error:**
Auto regeneration erased manual edits on an invalidated map, and normal folding copied rejected summaries into a searchable review note. A store category could replace a same-name custom steering file. Root index exposed disabled directives.

**Fix:**
Preserve edited maps during auto regeneration, leave invalidated edited maps withheld in place with a Dream reconciliation warning, respect role-based steering and omit context-disabled steering from generated root rows. Filter withheld maps in the HTML viewer. Focused regressions passed.
