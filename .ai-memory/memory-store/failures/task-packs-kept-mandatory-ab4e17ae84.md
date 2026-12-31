---
store_path: failures/task-packs-kept-mandatory-ab4e17ae84
title: "Task packs kept mandatory steering above the requested budget but gave no usable"
summary: "Task packs kept mandatory steering above the requested budget but gave no usable retry size"
priority: medium
tags: [failure, field-audit, fix, retrieval]
schema_version: 1.3
last_updated: "2026-12-24T11:44:05-03:00"
valid_from: "2026-12-24T11:44:05-03:00"
occurrences: 1
error_signature: "task packs kept mandatory steering above the requested budget but gave no usable retry size."
---

## Occurrence 1 — 2026-12-24T11:44:05-03:00

**Error:**
Task packs kept mandatory steering above the requested budget but gave no usable retry size.

**Fix:**
Estimate the full rendered steering text and re-render the first eligible source under the changing file share cap before recommending a retry. A disposable 1.8.1 install reported 1134 steering tokens for 700 and 900 requests. The suggested 1497-token retry delivered evidence. A no_match control received no suggestion.
