---
store_path: failures/direct-reads-rendered-closed-b09feb8c8e
title: "Direct reads rendered Closed (current), Closed (pending), Closed (promoted) and "
summary: "Direct reads rendered Closed (current), Closed (pending), Closed (promoted) and Closed (stale-line) without a closure"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-26T20:00:12-03:00"
valid_from: "2026-12-26T20:00:12-03:00"
occurrences: 1
error_signature: "direct reads rendered closed (current), closed (pending), closed (promoted) and closed (stale-line) without a closure."
---

## Occurrence 1 — 2026-12-26T20:00:12-03:00

**Error:**
Direct reads rendered Closed (current), Closed (pending), Closed (promoted) and Closed (stale-line) without a closure.

**Fix:**
Only render a closure for a successor, closed timestamp, stale status or a structured evidence exclusion. Keep copied prose unchanged.
