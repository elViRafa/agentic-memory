---
store_path: architecture/decisions/phase-two-semantic-index
title: "Phase 2 semantic vectors in the private SQLite index"
summary: "The rebuildable private SQLite index holds little-endian float32 document vectors per relative path and backend model"
priority: medium
tags: [sqlite, search, embeddings, decisions]
schema_version: 1.3
last_updated: "2026-12-04T10:34:17-03:00"
valid_from: "2026-12-04T10:34:17-03:00"
evidence: [src/memory_fabric/storage/index.py, src/memory_fabric/storage/search.py, src/memory_fabric/storage/semantic.py, tests/test_retrieval.py]
---

The rebuildable private SQLite index holds little-endian float32 document vectors per relative path and backend model. Each row carries the indexed content hash. Refresh only missing or invalidated vectors, guard persistence against index changes during embedding, and remove vectors via the file foreign key. Existing index schemas migrate in place and evidence backfill preserves document vectors. Warm semantic search embeds only the query string. Losing access to a cache or embedder leaves the lexical path available.

On the 500-note workload, five warm calls took 56.8–62.4 ms with a 384-dimensional injected backend and 74.9–86.1 ms with FastEmbed 0.9.1 and all-MiniLM-L6-v2. The real backend took 17.91 s to initialize and populate the cache from a fresh process with model files already downloaded.
