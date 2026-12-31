---
store_path: failures/a-successor-edge-surfaced-d6cb19b0ff
title: "A successor edge surfaced a note under an ignored nested directory. Close propos"
summary: "A successor edge surfaced a note under an ignored nested directory"
priority: medium
tags: [acceptance, failure, fix, p1]
schema_version: 1.3
last_updated: "2026-12-27T18:04:30-03:00"
valid_from: "2026-12-27T18:04:30-03:00"
occurrences: 1
error_signature: "a successor edge surfaced a note under an ignored nested directory. close proposals accepted a marked successor, linked flat sections were writable, and a deleted source remained in compiled startup."
---

## Occurrence 1 — 2026-12-27T18:04:30-03:00

**Error:**
A successor edge surfaced a note under an ignored nested directory. Close proposals accepted a marked successor, linked flat sections were writable, and a deleted source remained in compiled startup.

**Fix:**
Apply existing searchable-path rules to successors and maps, reuse destination checks on promote-close, check the section boundary, and require live keys in the consolidated cache. New tests reproduced all four on the intermediate build and passed with the fixes.
