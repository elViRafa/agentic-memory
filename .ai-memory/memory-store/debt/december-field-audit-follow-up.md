---
store_path: debt/december-field-audit-follow-up
title: "December 23 field audit and implementation sequence"
summary: "The December 23 audit inventoried 11 distinct sibling stores with 1,045 entries"
priority: medium
tags: [field-audit, roadmap, retrieval, portuguese, windows, release]
schema_version: 1.3
last_updated: "2026-12-23T17:00:42-03:00"
valid_from: "2026-12-23T17:00:42-03:00"
evidence: [docs/field-audit-and-priorities-2026-12-23.md]
---

The December 23 audit inventoried 11 distinct sibling stores with 1,045 entries. Six active siblings recorded 841 MCP calls from December 6 to the audit cutoff. There were 9 missing direct reads among 241 reads, 9 zero-hit searches among 50 searches, 100 pending items, and 14 passing cases out of 15 configured sibling retrieval cases. All 164 recorded context packs had query or file scope. Two of four Portuguese probes missed their intended note and all four English probes found theirs. The report contains the exact queries and data limits.

Implementation sequence: protect Dream status, make evaluation and evidence coverage explicit, return canonical store references and improve budget-limited recovery, add bilingual field fixtures, then improve review triage and linked evidence. Two app-calculo-ativos-exterior notes refer to paths under sibling irglobal-app, so explicit linked-repository alias support can resolve durable source paths once configured.

The local main checkout reported 1.5.0 with substantial uncommitted changes at `cc9c73e`. The installed CLI and MCP reported 1.7.1, and upstream was 1.8.1 at `19cd09c`. Recheck at startup and use a clean worktree from the current intended baseline. Preserve the audit report and local changes. Windows Python 3.14 with MCP SDK 1.27.2 passed 624 local tests with three skips. The upstream isolated source suite passed 626 tests and had three failures requiring an installed CLI launcher. All ten hook and MCP tests passed after a temporary 1.8.1 install. Run release checks against an installed build so the MCP subprocess imports the same version. If inherited Git config variables cause the documented empty-value failure, set `GIT_CONFIG_COUNT=0` for the test process only.
