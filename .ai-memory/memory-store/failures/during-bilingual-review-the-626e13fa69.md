---
store_path: failures/during-bilingual-review-the-626e13fa69
title: "During bilingual review the rg command omitted explicit literal content argument"
summary: "During bilingual review the rg command omitted explicit literal content arguments, failing TokenSearchTests.test_rg_searches_content_tokens_not_the_whole_sentence"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-25T18:14:31-03:00"
valid_from: "2026-12-25T18:14:31-03:00"
occurrences: 1
error_signature: "during bilingual review the rg command omitted explicit literal content arguments, failing tokensearchtests.test_rg_searches_content_tokens_not_the_whole_sentence."
---

## Occurrence 1 — 2026-12-25T18:14:31-03:00

**Error:**
During bilingual review the rg command omitted explicit literal content arguments, failing TokenSearchTests.test_rg_searches_content_tokens_not_the_whole_sentence.

**Fix:**
Retain escaped literal arguments alongside distinct accent patterns. Reinstalled and verified the original regression test.
