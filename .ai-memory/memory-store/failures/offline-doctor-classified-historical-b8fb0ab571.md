---
store_path: failures/offline-doctor-classified-historical-b8fb0ab571
title: "Offline Doctor classified historical run instructions such as 'do not use this r"
summary: "Offline Doctor classified historical run instructions such as 'do not use this receipt as the current adapter pointer' as ADRs under a diary prefix"
priority: medium
tags: [adr, december-2026, doctor, failure, fix]
schema_version: 1.3
valid_from: "2026-12-05T20:48:38-03:00"
occurrences: 1
error_signature: "offline doctor classified historical run instructions such as <val> as adrs under a diary prefix."
last_updated: "2026-12-05T21:24:32-03:00"
---

## Occurrence 1 — 2026-12-05T20:48:38-03:00

**Error:**
Offline Doctor classified historical run instructions such as 'do not use this receipt as the current adapter pointer' as ADRs under a diary prefix.

**Fix:**
Require explicit decision markers in ADR placement diagnostics and test both a run receipt and a decision placed under fine-tuning.
