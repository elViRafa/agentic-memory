---
store_path: failures/a-note-with-closed-0db489d585
title: "A note with closed_at but no successor was labeled Closed on direct read yet ret"
summary: "A note with closed_at but no successor was labeled Closed on direct read yet returned as current guidance, including standing decisions"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T17:58:10-03:00"
valid_from: "2026-12-27T17:58:10-03:00"
occurrences: 1
error_signature: "a note with closed_at but no successor was labeled closed on direct read yet returned as current guidance, including standing decisions."
---

## Occurrence 1 — 2026-12-27T17:58:10-03:00

**Error:**
A note with closed_at but no successor was labeled Closed on direct read yet returned as current guidance, including standing decisions.

**Fix:**
Project timestamp-only closures through the existing index status, emit closed pointers without inventing a successor, and withhold bodies from maps, compiled startup, posture and task/keyword retrieval. Synthetic indexed and fallback closure checks and delivery regressions passed.
