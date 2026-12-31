---
store_path: architecture/remediation/december-acceptance-recheck
title: "December 5 acceptance recheck on Memory Fabric v1.7.0"
summary: "The published release from `c13a3d1` passed all 18 release workflow jobs"
priority: medium
tags: [december-2026, remediation, verification, fastembed, digest, rollout]
schema_version: 1.3
last_updated: "2026-12-05T16:18:32-03:00"
valid_from: "2026-12-05T15:32:56-03:00"
evidence: [docs/remediation-plan-2026-12.md, "commit:da4e6384c9cf78cd5c3d63984733c78958cf2749"]
---

# December 5 acceptance recheck

The published release from `c13a3d1` passed all 18 release workflow jobs. Fresh full Windows suites each passed 605 tests, with one skip and 152 passing subtests. Coverage was 85.86% on MCP 1.27.2 using the editable checkout and 85.95% on MCP 2.3.0 using the installed release wheel. Ruff lint and format, mypy, release evidence, and release rule sync passed. The largest source file was 24,854 bytes. The 135 checked source, test, benchmark and package files matched the release tree except the editable version constant. The original main checkout is still at v1.5.0 with local work, two commits behind the v1.7.0 tracking branch.

## P2.2 performance recheck

- Live `search-sermons` used 553 note bodies, an isolated SQLite index per mode and lexical recall. All samples found `architecture/ask-spurgeon-rag`. Warm standalone samples in ms: 190.49, 171.43, 177.35, 177.60, 162.66, 161.59. Warm pre-parsed samples: 166.88, 154.90, 150.02, 134.26, 134.05. Both met the 200 ms gate.
- The deterministic 500-note fixture on Windows, Python 3.14.0 and SQLite 3.50.4 retained 500 vectors of dimension 384. Cold embedding calls had batch sizes 1 and 500. Every warm sample embedded one query. Injected warm samples in ms: 54.18, 46.04, 49.67, 43.33, 42.00. Real FastEmbed 0.9.1 with cached all-MiniLM-L6-v2 warmed to 105.63, 91.86, 87.28, 99.19, 90.12. The stock benchmark rerun gave 135.678, 157.879, 138.088 ms warm. The checkpoint's passing real FastEmbed run used Python 3.13.14 and peaked at 75.70 ms. Compare both interpreters on the same corpus before attributing the gap to an engine change.

## P4.3 performance recheck

- Two fresh-process series of ten runs per workspace, using the installed v1.7.0 CLI and cutoff 2026-11-28, returned stable output bytes. `search-sermons` maxima were 1426.31 and 1305.92 ms. `Controle-gastos` maxima were 754.51 and 442.50 ms. The all-samples-under-500-ms release gate is open.
- In the second series, direct digest rendering peaked at 185.54 ms for `search-sermons` and 27.80 ms for `Controle-gastos`. The CLI's `--version` launch peaked at 696.70 and 349.86 ms respectively. Profile process startup, imports and rendering before changing note selection or output.

## Other open acceptance work

The current fleet measurements are in `debt/phase-three-post-release-rollout`. Field Diary isolation and pruning tests passed. Its read-only prune preview identified 2,105 low-volume project IDs covering 2,757 events, which require identification before cleanup. Cross-repo search placed the real `decisions/mobile-notification-relay` first and task context included it with an in-memory link setting. The real workspace links and global directives are optional configuration and were absent during the audit.

## December 5 implementation follow-up

The isolated candidate da4e638 passed the matched FastEmbed timing and digest timing gates. Both Windows SDK suites passed 607 tests with one skip and 153 passing subtests. Final digest maxima were 205.469 ms and 165.130 ms. The current and nearest historical sentence-probe corpora passed. The precise original 576-note corpus is still unlocated. The December remediation checkpoint and the sibling evidence directory contain the raw timing and profile output.
