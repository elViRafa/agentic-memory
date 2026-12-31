---
store_path: failures/the-cap-section-text-dd8ac9fdaa
title: "The _cap_section_text budget loop could repeat forever in eval at max_tokens=80 "
summary: "The _cap_section_text budget loop could repeat forever in eval at max_tokens=80 and a 20-token file cap"
priority: medium
tags: [context, eval, failure, fix, search-sermons, token-budget]
schema_version: 1.3
last_updated: "2026-12-04T10:01:15-03:00"
valid_from: "2026-12-04T10:01:15-03:00"
occurrences: 1
error_signature: "the _cap_section_text budget loop could repeat forever in eval at max_tokens=<n> and a <n>-token file cap. trimming a <n>–<n> character summary and appending the same truncation marker could leave the output unchanged."
---

## Occurrence 1 — 2026-12-04T10:01:15-03:00

**Error:**
The _cap_section_text budget loop could repeat forever in eval at max_tokens=80 and a 20-token file cap. Trimming a 67–93 character summary and appending the same truncation marker could leave the output unchanged.

**Fix:**
Use one bounded character cut that reserves marker space and accounts for the estimator's divisor change at 100 characters. Prefer a complete line only when its final estimate fits. Keep the timeout-backed regression in tests/test_retrieval.py. The original fixture used 20 estimated tokens and its slowest call across 1,000 trials was 0.029 ms.
