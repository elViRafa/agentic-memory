---
store_path: architecture/remediation/p1-adoption-fallback
title: "P1 capped fallback fixture preservation"
summary: "Existing fixtures retained 14 passes indexed and rg-enabled, 13 forced Python"
priority: medium
tags: [retrieval, fallback, performance]
schema_version: 1.3
last_updated: "2026-12-25T21:55:50-03:00"
valid_from: "2026-12-25T21:55:50-03:00"
---

Existing fixtures retained 14 passes indexed and rg-enabled, 13 forced Python. Large-store case 3 ranked third indexed. At K5, checkpoint 1c17a55 and parent 57c535e each had 0/5 Python hits, recovering rank 3 with max_results 1500. Ripgrep hit 5/5 and 4/5 respectively. Python task at 4000 delivered it. Consistent with preexisting candidate displacement. Fresh checkpoint-only broad medians 97/442 ms for 50/1000 notes. Retain index, check supported fallback paths and record cap frequency before optimization.
