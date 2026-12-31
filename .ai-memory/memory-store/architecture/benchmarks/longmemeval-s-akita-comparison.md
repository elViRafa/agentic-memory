---
store_path: architecture/benchmarks/longmemeval-s-akita-comparison
title: "LongMemEval-S comparison with Akita ai-memory"
summary: "Comparison for the Memory Fabric cleaned S baseline (`architecture/benchmarks/longmemeval-s-retrieval`)"
priority: medium
tags: [benchmarks, longmemeval, retrieval, akita]
schema_version: 1.3
last_updated: "2026-12-09T07:35:23-03:00"
valid_from: "2026-12-09T07:35:23-03:00"
evidence: [benchmarks/longmemeval/README.md, benchmarks/longmemeval/run.py]
---

Comparison for the Memory Fabric cleaned S baseline (`architecture/benchmarks/longmemeval-s-retrieval`). The closest published Akita comparison is its zero-LLM FTS whole-session component run on the same cleaned split (SHA-256 `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`). Akita reported 97.2% hit@5 across 470 answerable questions. Memory Fabric scored 96.17% (452/470), about one percentage point lower. Both methods index whole sessions. This is a comparison of published component measurements with separate harnesses.

Akita's v3.7.0 release benchmark used the original S dataset and replayed the shipped capture hooks. For hit@5, hit@10, mean fractional evidence recall@5, and mean fractional evidence recall@10 respectively, Akita reported 95.3%, 97.0%, 89.4%, and 93.4% with FTS plus its observation stream, and 94.5%, 97.2%, 88.0%, and 93.7% with local embeddings plus the stream. The corresponding Memory Fabric scores were 96.17%, 96.60%, 89.70%, and 92.01%. Fractional recall was recomputed from `scratch/longmemeval-s/full/questions.jsonl` as the mean per-question fraction of gold sessions retrieved. Complete-evidence recall requires all gold sessions and was 81.06% at 5 and 86.60% at 10 for Memory Fabric. Keep the dataset and capture differences visible when citing release comparisons.

Memory Fabric's multi-session slice (121 scored questions) hit at least one evidence session at 5 for 97.52% of questions, while complete-evidence recall was 65.29% at 5 and 77.69% at 10. The gap identifies an opportunity to retrieve additional evidence for questions that require multiple sessions.

Sources: [Akita whole-session decomposition](https://github.com/akitaonrails/ai-memory/blob/main/docs/benchmarks/longmemeval-s-decomposition-2026-10-12.md#pipeline-and-component-numbers-hit5), [Akita v3.7.0 release run](https://github.com/akitaonrails/ai-memory/blob/main/docs/benchmarks/longmemeval-s-3.7.0-release.md), [Akita metric definitions](https://github.com/akitaonrails/ai-memory/blob/main/evals/README.md#retrieval--longmemeval-benchmark).
