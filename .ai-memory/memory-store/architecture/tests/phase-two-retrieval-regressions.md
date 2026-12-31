---
store_path: architecture/tests/phase-two-retrieval-regressions
title: "Phase 2 retrieval regression and performance checks"
summary: "Cover startup map fallback and budget packing, coherent reuse of embeddings through reopen and v4-to-v5 migration, per-file cache refresh, model switching and removal, and lexical fallback"
priority: medium
tags: [tests, retrieval, eval, regression]
schema_version: 1.3
last_updated: "2026-12-04T10:34:17-03:00"
valid_from: "2026-12-04T10:34:17-03:00"
evidence: [tests/test_retrieval.py, tests/test_recall_delivery.py, tests/test_sync_agents.py, src/memory_fabric/eval/memory_quality.py]
---

Cover startup map fallback and budget packing, coherent reuse of embeddings through reopen and v4-to-v5 migration, per-file cache refresh, model switching and removal, and lexical fallback. Check indexed and filesystem task recall with `fix jump` and `src/scenes/GameScene.js` open. The relevant failure appears with an evidence-only citation and little lexical overlap, while a distinct qualified file with the same basename and a broken note stay out.

For the sentence probe, reuse the bodies already parsed by eval, Unicode-fold each body once, and check same-line adjacency only for pairs that can improve the rarity score. The complete warm-index probe on the 576-note search-sermons store took 154–187 ms, down from 13.01 s. The no-save eval scored 93 and exited 1 against the existing priority-inflation gate, with missing fixture and broken evidence checks also present.
