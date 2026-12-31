---
store_path: decisions/evidence-verification-advisory-lines
title: "Evidence checks are read-only and stale lines stay eligible for recall"
summary: "`ai-memory verify`, `verify --check`, and the `--no-mark` alias report findings without changing review markers"
priority: medium
tags: [verify, evidence, recall, cli]
schema_version: 1.3
last_updated: "2026-12-05T14:48:30-03:00"
valid_from: "2026-12-04T10:01:15-03:00"
evidence: [src/memory_fabric/storage/verify.py, src/memory_fabric/storage/_evidence.py, src/memory_fabric/cli/parser.py, src/memory_fabric/cli/_workspace.py, tests/test_verify.py]
---

`ai-memory verify`, `verify --check`, and the `--no-mark` alias report findings without changing review markers. `verify --apply` updates verifier-owned markers. Preserve the `verify_evidence` Python API's `mark_broken` default for existing callers. Use `mark_broken=False` for read-only library calls such as eval.

Resolve explicit and bare store citations in the selected store, including snapshots. Source paths and commits resolve in the project tree. Skip generic URIs and home-relative paths. A missing target is `broken-evidence` and fails verification. A line past EOF is reported in `stale_lines` and keeps an otherwise current note eligible for recall. Apply reclassifies a `broken-evidence` marker when only a line advisory remains, clears verifier-owned markers when the findings disappear, and preserves other review states.
