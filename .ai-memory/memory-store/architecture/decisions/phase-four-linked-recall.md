---
store_path: architecture/decisions/phase-four-linked-recall
title: "Phase 4 linked repository recall and evidence"
summary: "The caller configures related repositories as a list of paths or a map of explicit aliases"
priority: medium
tags: [phase-four, recall, evidence, global-memory]
schema_version: 1.3
last_updated: "2026-12-04T15:54:26-03:00"
valid_from: "2026-12-04T15:54:26-03:00"
evidence: [src/memory_fabric/storage/related.py, src/memory_fabric/storage/verify.py, src/memory_fabric/storage/retrieve.py, tests/test_related_repos.py]
---

The caller configures related repositories as a list of paths or a map of explicit aliases. Include-related is opt-in in CLI and MCP. Related recall scans the directly linked granular stores without building related indexes or loading their environment, and labels results using the resolved alias. Verification resolves repo citations against configured repositories, keeps stale lines advisory, and reports unavailable or ambiguous links as skipped. Cross-workspace regression tests compare the linked fixture tree before and after.

Global init creates the Tier 0 directives scaffold through the OS-aware global root and preserves an existing scaffold or user-authored file. The MCP global read tool exposes that same file.
