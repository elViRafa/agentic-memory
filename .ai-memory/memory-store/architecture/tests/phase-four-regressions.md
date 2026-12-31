---
store_path: architecture/tests/phase-four-regressions
title: "Phase 4 local verification and search-sermons comparison"
summary: "On Windows the editable checkout passed 601 tests, with 1 skipped and 149 passing subtests"
priority: medium
tags: [phase-four, verification, coverage, retrieval, benchmark]
schema_version: 1.3
last_updated: "2026-12-04T15:54:26-03:00"
valid_from: "2026-12-04T15:54:26-03:00"
evidence: [IMPLEMENTATION_SUMMARY.md, tests/test_bootstrap.py, tests/test_related_repos.py, tests/test_digest.py, tests/test_mcp_compatibility.py]
---

On Windows the editable checkout passed 601 tests, with 1 skipped and 149 passing subtests. The independent runs on MCP 1.30.0 and 2.3.0 reproduced the counts. Ruff lint, Ruff format, mypy, sync-agents --check, MCP wire contracts, real stdio and SSE, recall delivery, version truth, and hook end-to-end checks passed. The largest of 94 Python source files is 24,854 bytes.

The editable no-save search-sermons eval used SQLite in temporary storage outside the downstream repository. It scored 94 and exited 1 with 61 broken-evidence checks, a missing fixture, priority inflation at 177/547, and 117 advisory checks. Warm sentence probes were 180.9, 164.9 and 196.8 ms compared with the earlier Phase 3 checkpoint of 99.0–100.8 ms. An interleaved run measured Phase 3 and Phase 4 warm medians of 160.9 and 160.6 ms on the same host, with one Phase 4 sample at 257.3 ms. All report paths were empty and the downstream Git status matched.
 
P3.4 remains post-release rollout work.
