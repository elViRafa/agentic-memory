---
store_path: debt/phase-three-post-release-rollout
title: "Phase 3 rollout status after the v1.7.0 pilot"
summary: "P3.4 is open after applying v1.7.0 in agentic-memory and the search-sermons pilot"
priority: medium
tags: [rollout, phase-three, post-release, workspace-upgrade]
schema_version: 1.3
last_updated: "2026-12-05T16:18:32-03:00"
valid_from: "2026-12-04T14:18:31-03:00"
evidence: [docs/remediation-plan-2026-12.md, "commit:da4e6384c9cf78cd5c3d63984733c78958cf2749"]
---

P3.4 is open after applying v1.7.0 in agentic-memory and the search-sermons pilot. Both repeat upgrade previews and agent-rule sync checks passed. The release was verified and published before either rollout.

- agentic-memory used a dedicated published-wheel runtime beside the original editable installation. It refreshed Cursor hooks and maps, repaired both broken citations and lowered five notes in priority. Evidence verification passed all 31 checked notes. Eval scored 94 with exit 1 for priority inflation and the missing default retrieval fixture. The candidate cleanup preview found nothing to prune.
- search-sermons upgraded its Python 3.13 environment from 1.4.6 to v1.7.0 with MCP 1.30.0 retained. Git hooks, Cursor hooks, the merge driver, project MCP configuration, managed rules and generated views were repaired. Broken evidence fell from 61 to 45 across 255 checked files. Eval rose to 95 with exit 1, and 19 reviews remained after 41 false proposals were archived and three supported supersessions were promoted. High priority fell from 178 of 551 to 159 of 552 notes. Recover only source-backed citations and review open handoffs by workstream.
- Both five-case suites passed using explicit `bench --suite` files. The default `evals/retrieval.yaml` fixtures are open. The project's Memory Fabric MCP rules prohibit raw writes inside the store, and the tool set used in the rollout has no retrieval fixture writer.
- GamePilgrimProgress, Controle-gastos and notification-droid have only been checked read-only in this rollout. Their migration, steering, citation, hook and fixture tasks remain in the remediation checklist.

P3.3 passed the duplicate review criterion. Two consecutive applied light Dreams on a copy of the repaired pilot store each started and ended with 62 queue records and added zero proposals or duplicates. The live queue and Git status matched before and after. The offline Doctor recount remains above the required limits. Search-sermons had 25 against a limit of 8, Controle-gastos had 5 against 2, and notification-droid had 3 against 1. GamePilgrimProgress was tracked separately at 15. Original baselines were 35, 10, 8, and 22, respectively. The targeted false-positive warnings were absent in all four.

## December 5 independent recheck

The v1.7.0 audit used the shared release runtime to get comparable Doctor and evidence counts. All five offline Doctor commands exited 0. The original >75% gate remains unmet on every gated workspace. Counts below were observed before the audit memory writes.

| Workspace | Doctor warnings | Evidence | Agent rule sync | Eval |
|---|---:|---|---|---|
| agentic-memory | 20 | 0 broken, 0 stale across 31 files | Pass | 93, exit 1 |
| search-sermons | 25 (limit 8) | 45 broken, 0 stale across 255 files | Pass | 95, exit 1 |
| GamePilgrimProgress | 15 (tracked separately) | 2 broken, 7 stale across 54 files | Fail | 95, exit 1 |
| Controle-gastos | 5 (limit 2) | 0 broken across 36 files | Fail | 89, exit 1 |
| notification-droid | 3 (limit 1) | 1 broken across 11 files | Fail | 95, exit 0 |

The pilot still had 19 pending reviews. Its own v1.7.0 binary gave an empty upgrade preview, while the equally versioned shared binary proposed changing existing hook executable paths. Use the intended workspace binary for repeat previews. The package repo now previews a generated-view refresh. Of the other workspaces, GamePilgrimProgress has legacy Git hooks and lacks Cursor hooks. Controle-gastos and notification-droid lack Git and Cursor hooks. The latter two previewed agent-rule and map changes even though missing hooks require the separate installation steps. Default retrieval fixtures were absent in all workspaces, while both explicit five-case suites passed again. The prior pilot copy passed the duplicate-review criterion, and the latest recount showed none of the targeted false positives.

## December 5 applied continuation

The published v1.7.0 pilot now has zero pending reviews and 31 broken-evidence notes across 255 checked files. All downstream workspace evidence checks passed. The package, pilot, GamePilgrimProgress and Controle-gastos default fixtures each passed five retrieval cases. GamePilgrimProgress verified its migrated and repaired citations, and Controle-gastos committed the requested generated rules in bae8d2e. Notification-droid verified its renamed Mercado Pago source citation.

Both repeated Dreams on the repaired pilot copy started and ended with 62 reviews and created zero duplicates. The pilot still exceeds the offline Doctor gate at 14 warnings versus 8. Controle-gastos and notification-droid passed at one warning each. GamePilgrimProgress recorded eight separately. Use the December checkpoint and citation ledger for missing artifact details.
