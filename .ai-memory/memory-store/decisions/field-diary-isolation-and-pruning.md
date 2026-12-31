---
store_path: decisions/field-diary-isolation-and-pruning
title: "Isolate the Field Diary and prune only selected project IDs"
summary: "Pytest forces `MEMORY_FABRIC_DIARY=0` and sets a temporary `MEMORY_FABRIC_HOME`"
priority: medium
tags: [diary, tests, benchmarks, cli]
schema_version: 1.3
last_updated: "2026-12-04T10:01:15-03:00"
valid_from: "2026-12-04T10:01:15-03:00"
evidence: [tests/conftest.py, src/memory_fabric/eval/bench.py, src/memory_fabric/diary/prune.py, tests/test_diary.py, tests/test_bench.py]
---

Pytest forces `MEMORY_FABRIC_DIARY=0` and sets a temporary `MEMORY_FABRIC_HOME`. Tests that exercise consent use isolated homes. The coding-memory benchmark disables recording for its run and restores the previous environment setting afterward. Set `MEMORY_FABRIC_DIARY=0` on ad-hoc workspace diagnostics.

`ai-memory diary prune-ephemeral` previews hashed project IDs with one or two events. Low volume is a candidate signal. Apply with repeatable `--project <id>` flags and recheck the current counts under the writer's locks before rewriting shards. Atomic file replacement preserves unrelated and malformed rows. Regression tests use an isolated diary, including an approved diary for the benchmark check.
