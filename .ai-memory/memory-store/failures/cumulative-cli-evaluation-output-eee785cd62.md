---
store_path: failures/cumulative-cli-evaluation-output-eee785cd62
title: "Cumulative CLI evaluation output failed the repository mypy gate on EvalResult. "
summary: "Cumulative CLI evaluation output failed the repository mypy gate on EvalResult"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-26T20:03:31-03:00"
valid_from: "2026-12-26T20:03:31-03:00"
occurrences: 1
error_signature: "cumulative cli evaluation output failed the repository mypy gate on evalresult. the revised cached startup lists also needed annotations."
---

## Occurrence 1 — 2026-12-26T20:03:31-03:00

**Error:**
Cumulative CLI evaluation output failed the repository mypy gate on EvalResult. The revised cached startup lists also needed annotations.

**Fix:**
Narrow the checked memory output to EvalResult for evaluation_summary and type the cache fragment and key lists. Mypy passes all 99 source modules.
