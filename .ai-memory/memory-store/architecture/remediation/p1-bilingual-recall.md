---
store_path: architecture/remediation/p1-bilingual-recall
title: "P1 bilingual recall and checkpoint"
summary: "Local checkpoint 57c535ed88aecbbd35c9f8a3256842446dfd3b5a on codex/p1-read-budget includes the 30 reviewed files and hardlink protection"
priority: medium
tags: [retrieval, field-audit, portuguese, regression]
schema_version: 1.3
last_updated: "2026-12-25T16:59:43-03:00"
valid_from: "2026-12-25T16:59:43-03:00"
---

Local checkpoint 57c535ed88aecbbd35c9f8a3256842446dfd3b5a on codex/p1-read-budget includes the 30 reviewed files and hardlink protection. P0 remains prevention only. codex/p1-bilingual-recall in agentic-memory-p1-bilingual is based on that checkpoint. Four uncommitted files: storage/search.py, tests/test_bilingual.py, tests/bilingual.csv, docs/bilingual-recall.md. Keep BM25, overlap thresholds, lifecycle, storage and wire contracts. Use existing bilingual tags and independent task measurements. Ripgrep now includes accented candidates when a distractor hides Python fallback. Across three backends, both builds with/without tags produced the same synthetic gains (English 19 to 21, Portuguese 6 to 21 of 21 for top five and task at 700/900/4000). No field metadata was installed. Read-only replay matched eight audit outcomes. The Pix citation is still broken and a real successor is unconfirmed. Read-only in-memory tag experiment on 18 other mapped cases produced 18/18 English and 5/18 Portuguese before, 18/18 both after using bilingual terms. Existing field cases 14/15 with historical case unresolved. Review packet stored locally in Codex visualizations 2026/12/25/01a2aebd-ba91-7953-b97e-b8b5921456fe/proposal. No release or push.
