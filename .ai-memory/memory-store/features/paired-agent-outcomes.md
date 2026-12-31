---
store_path: features/paired-agent-outcomes
title: "Step 4 paired agent outcome benchmark"
summary: "The recall checklist Step 4 executable benchmark lives in `benchmarks/coding-memory/agent-outcomes/` and records history in distinct native MCP seed sessions"
priority: medium
tags: [evaluation, recall, codex, benchmark]
schema_version: 1.3
last_updated: "2026-11-28T08:45:52-03:00"
valid_from: "2026-11-28T08:45:52-03:00"
evidence: [benchmarks/coding-memory/recall-step-4.md, benchmarks/coding-memory/agent-outcomes/trial.py]
---

The recall checklist Step 4 executable benchmark lives in `benchmarks/coding-memory/agent-outcomes/` and records history in distinct native MCP seed sessions. Both fresh, ephemeral Codex arms use matching synthetic checkout and prompt hashes and the same workspace MCP tool definitions. Only the on arm's lookup delegates to the isolated Memory Fabric store. Scope approval to this trial MCP server in both arms: the CLI's default tool approvals made all four initial pairs unavailable. Frozen outcome checks on the subsequent four pairs passed 3/4 on and 1/4 off using gpt-6.2-sol and the local 1.4.6 candidate. The Harbor on run changed the file correctly and failed the predeclared status field. See `benchmarks/coding-memory/recall-step-4.md` for results and the command to rerun after default retrieval changes.
