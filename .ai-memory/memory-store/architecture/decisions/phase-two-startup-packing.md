---
store_path: architecture/decisions/phase-two-startup-packing
title: "Phase 2 startup map packing and prompt headers"
summary: "Maps-first startup keeps root maps and uses `store/index` as a fallback for workspaces without category maps"
priority: medium
tags: [startup, retrieval, budget, decisions]
schema_version: 1.3
last_updated: "2026-12-04T10:34:17-03:00"
valid_from: "2026-12-04T10:34:17-03:00"
evidence: [src/memory_fabric/storage/context.py, src/memory_fabric/storage/_shared.py, tests/test_retrieval.py]
---

Maps-first startup keeps root maps and uses `store/index` as a fallback for workspaces without category maps. In crowded packs, the root maps get bounded previews. The packer keeps considering smaller sections after one cannot fit and protects always-on steering. Prompt fragments use compact section, priority, and update-date headers. Direct reads and the Markdown files retain their full frontmatter. The legacy full-mode cache is converted at read time and fragment readers accept either marker format.

The 4,000-token search-sermons startup moved from only `local/index` among the root maps at 3,188 tokens to all 13 category maps, the local index, steering, and the live posture at 3,371 tokens.
