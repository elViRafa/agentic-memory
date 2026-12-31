---
store_path: architecture/benchmarks/next-session-phase-five
title: "Phase 5 benchmark planning and implementation handoff"
summary: "Phase 5 refers to the benchmark work in ROADMAP.md §8"
priority: medium
tags: [phase-five, benchmark, handoff, longmemeval, locomo]
schema_version: 1.3
last_updated: "2026-12-04T16:25:45-03:00"
valid_from: "2026-12-04T16:25:45-03:00"
evidence: ["ROADMAP.md:769", IMPLEMENTATION_SUMMARY.md, benchmarks/coding-memory/README.md, docs/recall-implementation.md]
---

Phase 5 refers to the benchmark work in ROADMAP.md §8. The December improvement plan ends at Phase 4. P3.4 remains tracked separately in debt/phase-three-post-release-rollout.

Start from the verified Phase 4 editable main checkout at cc9c73e (v1.5.0) with Phases 1–4 present as working-tree changes. Read the Phase 4 checkpoint, the December plan and audit, the benchmark README and paired agent outcomes. Use architecture/tests/phase-four-regressions for verification details. The baseline is 601 passed, 1 skipped and 149 passing subtests, with coverage of 85.91% on MCP 1.30.0 and 86.01% on MCP 2.3.0. Respect existing user-authored rules, hooks and project memory.

Plan against the existing ai-memory bench contracts and benchmark fixtures. Verify upstream LongMemEval S, then M, and LoCoMo data access, revisions, licenses, splits, scoring, runtime and any model or credential requirements. Build a small reproducible adapter around the existing ingestion and recall APIs, with deterministic smoke fixtures. Record retrieval metrics separately from answer scores and score only executed runs. Expand the existing coding benchmark across disposable multi-session repositories with matched memory-on/off controls, frozen cases and checks, and clear reporting for retrieval and agent outcomes. Keep publication, standalone repository creation, and rollout separate from local build and verification.

For benchmark runs and diagnostics set MEMORY_FABRIC_DIARY=0 and pass it explicitly to MCP stdio subprocesses. Clear GIT_CONFIG_COUNT in the Windows PowerShell process launching pytest. Keep input data, caches, and experimental outputs isolated from real downstream workspaces. Verify each increment and finish with the normal test, lint, format, type and sync checks. Record versions, settings, sample sizes, reproducible commands, measurements and blocked gates in the local Phase 5 checkpoint and Memory Fabric.
