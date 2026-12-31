---
store_path: failures/during-the-downstream-rollout-d4b2adb061
title: "During the downstream rollout, the already-connected server's older secret scann"
summary: "During the downstream rollout, the already-connected server's older secret scanner redacted restored runbook paths in note bodies even after the workspace wheel had been upgraded"
priority: medium
tags: [failure, fix, mcp, redaction, release, rollout]
schema_version: 1.3
last_updated: "2026-12-05T14:55:02-03:00"
valid_from: "2026-12-05T14:55:02-03:00"
occurrences: 1
error_signature: "during the downstream rollout, the already-connected server's older secret scanner redacted restored runbook paths in note bodies even after the workspace wheel had been upgraded."
---

## Occurrence 1 — 2026-12-05T14:55:02-03:00

**Error:**
During the downstream rollout, the already-connected server's older secret scanner redacted restored runbook paths in note bodies even after the workspace wheel had been upgraded.

**Fix:**
Started a fresh MCP stdio session from the installed published wheel, asserted its advertised version was 1.7.0, and restored the nine affected bodies from their pre-write text with zero new redactions. Verified repaired citations with the same executable.
