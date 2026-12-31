---
store_path: architecture/benchmarks/longmemeval-s-retrieval
title: "LongMemEval-S cleaned retrieval baseline"
summary: "The first LongMemEval-S cleaned session-retrieval baseline ran all 500 cases on Python 3.14.0 and the local Memory Fabric 1.5.0 working tree based on cc9c73e7c425cb307203588c108e779419421c94"
priority: medium
tags: [benchmarks, longmemeval, retrieval]
schema_version: 1.3
last_updated: "2026-12-08T19:17:43-03:00"
valid_from: "2026-12-08T19:17:43-03:00"
evidence: [benchmarks/longmemeval/run.py, benchmarks/longmemeval/README.md, tests/test_longmemeval_benchmark.py]
---

The first LongMemEval-S cleaned session-retrieval baseline ran all 500 cases on Python 3.14.0 and the local Memory Fabric 1.5.0 working tree based on cc9c73e7c425cb307203588c108e779419421c94. Of 500 cases, 470 had evidence labels and 30 abstention cases were excluded from scoring. Overall recall-any/recall-all/nDCG were 0.9617/0.8106/0.8748 at 5 and 0.9660/0.8660/0.8850 at 10. Full runtime was 220.1 seconds. An independent check reconciled all 500 ranked rows with the pinned dataset and recomputed each metric and aggregate.

The standalone runner uses public store writes and indexed keyword search on one isolated store per question, with both speakers' timestamped turns and no global memory, semantic retrieval, or Field Diary. Only the scorer sees gold session IDs. Duplicate session IDs are collapsed by rank before cutoff. Normal ingestion recorded 157 text redactions. This measures session retrieval performance. The upstream reference runner uses user turns and derives labels from turns.

The MIT-licensed dataset revision is 98d7416c24c778c2fee6e6f3006e7a073259d48f and its S-file SHA-256 is d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442. Repro steps are in benchmarks/longmemeval/README.md. Per-case rankings and JSON and Markdown reports from this run are under the ignored scratch/longmemeval-s/full directory.
