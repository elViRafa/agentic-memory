---
store_path: architecture/tests/phase-three-lifecycle-regressions
title: "Phase 3 verification and remaining downstream gates"
summary: "Focused regressions covered init with custom CRLF prose, exact legacy cleanup, Windows hook exit propagation, stale hook repair, migration write failure and retry, review promotion and drop, rollout-c"
priority: medium
tags: [tests, regression, windows, eval]
schema_version: 1.3
last_updated: "2026-12-04T14:10:40-03:00"
valid_from: "2026-12-04T14:10:40-03:00"
evidence: [tests/test_sync_agents.py, tests/test_hooks_e2e.py, tests/test_phase_three_hygiene.py, tests/test_diary.py]
---

Focused regressions covered init with custom CRLF prose, exact legacy cleanup, Windows hook exit propagation, stale hook repair, migration write failure and retry, review promotion and drop, rollout-compatible eval, and concurrent lane handoffs. The full Windows suite reported 585 passed, 1 skipped, and 149 passing subtests. Ruff lint and format, mypy, and sync-agents check passed. The ripgrep fallback regression was fixed by keeping a glob switch for the legacy review exclusion. Editable search-sermons eval with a temporary SQLite cache scored 94 and exited 1. Warm sentence probes took 100.8, 100.6, and 99.0 ms. Remaining failing checks are 61 broken-evidence checks, a missing retrieval fixture, and 177 of 547 store entries with high priority. All four downstream upgrade previews passed, and targeted accent-slug false positives dropped to zero.
