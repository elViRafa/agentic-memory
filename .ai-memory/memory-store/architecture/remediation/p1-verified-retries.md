---
store_path: architecture/remediation/p1-verified-retries
title: "P1 section 3 recovery attribution"
summary: "During planning the user chose explicit, verified retries"
priority: medium
tags: [field-audit, retrieval, privacy]
schema_version: 1.3
last_updated: "2026-12-24T11:29:09-03:00"
valid_from: "2026-12-24T11:29:09-03:00"
---

During planning the user chose explicit, verified retries. Count a recovery only when the caller identifies the missing reference, selects a valid suggestion for that project, and the selected read succeeds. Unrelated or unmarked successful reads must not count. Diagnostics must retain only counts, with no raw paths or queries. This decision is for implementation, not evidence of a deployed change.
