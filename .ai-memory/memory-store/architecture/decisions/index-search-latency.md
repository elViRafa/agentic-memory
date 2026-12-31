---
store_path: architecture/decisions/index-search-latency
title: "Indexed search refresh and lexical latency"
summary: "The deterministic 500-note lexical benchmark lives at `benchmarks/coding-memory/search_latency.py`"
priority: medium
tags: [search, index, latency, benchmark]
schema_version: 1.3
last_updated: "2026-12-05T09:06:34-03:00"
valid_from: "2026-11-28T08:25:25-03:00"
---

The deterministic 500-note lexical benchmark lives at `benchmarks/coding-memory/search_latency.py`. Use separate processes with the same interpreter, an empty global store and a fresh index for cold timing. Warm p95 is the nearest rank over five repeats of the same 20 queries after a warm-up sequence. The Step 3 paired run on Windows measured 293.8 ms for release 1.4.6 and 65.1 ms for the candidate. Index synchronization and repeated corpus tokenization were the largest measured costs before optimization.

`sync_index` refreshes filesystem metadata on every call using directory entries and parses changed notes from the same read used to compute the content hash. Search caches tokens and folded phrase text by exact input text with bounded process-local caches. External edits and deletions remain visible on the next query. Both labeled recall fixtures and the existing 1,000-file maps-first startup gate passed. The controlled results and separate local model timing are in `benchmarks/coding-memory/recall-step-3.md`.

## December 5 FastEmbed acceptance

On the deterministic 500-note fixture, schema 6 reused all 500 cached vectors of dimension 384. The final change avoids creating paths for unchanged files, projects only ranking columns for keyword search, and reuses cosine norms after validating cached vectors. FastEmbed 0.9.1 with cached `sentence-transformers/all-MiniLM-L6-v2` files recorded a 75.70 ms maximum over 15 warm queries. The injected `custom:shake128-384` model recorded a 51.25 ms maximum over five warm queries. Each warm query embedded only its query input. Temporary indexes and `MEMORY_FABRIC_DIARY=0` kept measurements separate from live workspace state. The December 5 continuation in `docs/remediation-plan-2026-12.md` lists every sample.
