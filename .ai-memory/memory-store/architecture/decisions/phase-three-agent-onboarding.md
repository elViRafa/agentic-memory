---
store_path: architecture/decisions/phase-three-agent-onboarding
title: "Compile managed agent rules on init"
summary: "Init and sync-agents share the agent-rule compiler"
priority: medium
tags: [onboarding, agent-rules, compatibility]
schema_version: 1.3
last_updated: "2026-12-04T14:10:40-03:00"
valid_from: "2026-12-04T14:10:40-03:00"
evidence: [src/memory_fabric/storage/lifecycle.py, tests/test_sync_agents.py]
---

Init and sync-agents share the agent-rule compiler. AGENTS.md gains a marker-managed protocol even when the project already has instructions, with user prose and newline style preserved. Complete managed blocks refresh in place. The clean-legacy flag recognizes exact former templates, and malformed marker pairs are reported without rewriting their files. Repeated local sync and sync-agents --check reported zero drift.
