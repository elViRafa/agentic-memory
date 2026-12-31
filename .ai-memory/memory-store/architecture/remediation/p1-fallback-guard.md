---
store_path: architecture/remediation/p1-fallback-guard
title: "Bound recovery of named candidates on overflow"
summary: "On capped Python and ripgrep scans, reuse non-topical slots for current notes with two or more matching filename tokens"
priority: medium
tags: []
schema_version: 1.3
last_updated: "2026-12-26T10:40:07-03:00"
valid_from: "2026-12-26T10:40:07-03:00"
---

On capped Python and ripgrep scans, reuse non-topical slots for current notes with two or more matching filename tokens. Additional candidate loads bounded by pool size. Preserve topical candidates, thresholds, literal priority and identifier handling. All 14 prior fixture passes retained on each path. Case 3 Python 0/5 to 5/5 median 878 to 1056 ms. Ripgrep 5/5 to 5/5 median 460 to 653 ms. Body-only and saturated misses remain possible. Keep SQLite enabled.
