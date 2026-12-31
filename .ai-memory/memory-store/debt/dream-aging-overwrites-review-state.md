---
store_path: debt/dream-aging-overwrites-review-state
title: "Dream aging overwrites review and evidence state"
summary: "On 2026-12-23 a disposable candidate on upstream 1.8.1 (`19cd09c`) reproduced a P0 Dream bug"
priority: high
tags: [dream, lifecycle, review-status, broken-evidence, retrieval]
schema_version: 1.3
last_updated: "2026-12-23T17:01:02-03:00"
valid_from: "2026-12-23T17:00:42-03:00"
evidence: [docs/field-audit-and-priorities-2026-12-23.md, src/memory_fabric/storage/_dream_lifecycle.py, src/memory_fabric/storage/_evidence.py, src/memory_fabric/storage/review.py]
---

On 2026-12-23 a disposable candidate on upstream 1.8.1 (`19cd09c`) reproduced a P0 Dream bug. `_update_candidate_lifecycle` replaces `review_status` with `stale` for eligible non-standing notes older than 30 days with no successor, including notes marked `broken-evidence`, `pending` without pending tags, `promoted`, `dropped`, and `current`. A broken note became a search lead labeled stale and a tagless pending note stopped appearing in the pending filter. The same statuses under `decisions/` survived. This confirms the transition bug. Its prevalence in existing stores is unknown.

Start with a compatibility-preserving fix that only edits age-owned state and leaves evidence, reviews and successor links intact. Test the candidate step and the normal Dream path on temporary data, including 29, 30 and 31 days, standing and non-standing roles, repeat execution, apply and rollback. Treat separate freshness, evidence and review fields as follow-up design if the first fix can preserve existing records without a schema change.

The search-sermons near-miss RAG refusal fixture expected `fine-tuning/rag-refusal-near-miss-quality-bar-2026-11-11`, which was marked stale and had no successor in returned metadata. Search showed it at rank 60 of 112 despite a raw score higher than rank one because current entries sort ahead of stale entries. The task pack said `matched` and omitted it. Validate the note against its sources before changing its role or fixture expectation. The field observation does not establish how that note was marked stale.
