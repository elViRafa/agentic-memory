---
store_path: architecture/remediation/p1-bilingual-review
title: "P1 bilingual holdout and bounded fallback review"
summary: "On codex/p1-bilingual-recall, retain the topical threshold and local tags"
priority: medium
tags: [bilingual, review, retrieval, field-audit]
schema_version: 1.3
last_updated: "2026-12-25T18:17:41-03:00"
valid_from: "2026-12-25T18:17:41-03:00"
---

On codex/p1-bilingual-recall, retain the topical threshold and local tags. When the Portuguese NFC/NFD path scan overflows, prefer old fixed-string candidates and fill remaining slots with folded matches. On 500 synthetic notes this recovered the one literal target from 0/5 to 5/5 but a broad 1,000-note query cost 519 vs 347 ms. No schema or semantic changes. The 57 frozen probes in tests/bilingual_holdout.csv yielded identical keyword and task totals at 700/900/4000 across SQLite, Python and rg-enabled fallback on 57c535e and the reviewed code. Packet vocabulary improved English 12 to 14/21, Portuguese 4 to 12/21, mixed 3 to 4/4, ambiguity 2 to 3/3. Two of eight controls remained false positives. No rollout. One Pix citation is still missing, successor unconfirmed, and search-sermons case 2 still requires stale evidence review. Require new owner questions and authorized disposable copies before controlled adoption. See docs/bilingual-recall.md in bilingual worktree.
