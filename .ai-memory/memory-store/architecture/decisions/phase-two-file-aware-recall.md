---
store_path: architecture/decisions/phase-two-file-aware-recall
title: "Phase 2 Turn-1 task recall uses open-file evidence"
summary: "Turn-1 guidance asks agents to pass the known task as the combined-context query or use context_for_task_tool with comma-separated files_open"
priority: medium
tags: [retrieval, turn-one, evidence, decisions]
schema_version: 1.3
last_updated: "2026-12-04T10:34:17-03:00"
valid_from: "2026-12-04T10:34:17-03:00"
evidence: [src/memory_fabric/templates.py, src/memory_fabric/server.py, src/memory_fabric/storage/retrieve.py, tests/test_recall_delivery.py]
---

Turn-1 guidance asks agents to pass the known task as the combined-context query or use context_for_task_tool with comma-separated files_open. Task recall adds weight when an open file matches evidence in a failure or decision, including nested ADR paths. The lookup normalizes path separators and line suffixes, accepts basename-only citations, and distinguishes qualified sibling paths. File-only matches provide the cited evidence in the returned pack and still obey the standing lifecycle rules.
