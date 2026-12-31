---
store_path: architecture/remediation/p1-independent-cost
title: "Prune fallback enumeration while preserving bounded filename recovery"
summary: "In the isolated P1 independent candidate, use the pruned index directory walk for fallback and reuse Python sorted paths"
priority: medium
tags: [p1, independent, review]
schema_version: 1.3
last_updated: "2026-12-27T17:38:03-03:00"
valid_from: "2026-12-27T17:38:03-03:00"
---

In the isolated P1 independent candidate, use the pruned index directory walk for fallback and reuse Python sorted paths. rg body matches alone lose filename-only notes. Field median ms parent/pushed/review 387/534/403 for rg and 713/890/274 for Python. Directory enumerations fell 456 to 24 and 912 to 24. All 14 legacy successes retained across three paths. Keep the cap and scoring unchanged. Flat-corpus peak can rise. Body-only, saturated and collision cases can still miss. Retry budget covers first eligible only. Check every reference and actual passage.
