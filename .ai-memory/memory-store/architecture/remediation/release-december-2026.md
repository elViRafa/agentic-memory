---
store_path: architecture/remediation/release-december-2026
title: "December remediation shipped in Memory Fabric v1.7.0"
summary: "Memory Fabric v1.7.0 shipped from `c13a3d1519fb698e780ef8d473e9b8968196abd6` on December 5, 2026"
priority: medium
tags: [release, remediation, qualification, december-2026]
schema_version: 1.3
last_updated: "2026-12-05T15:15:45-03:00"
valid_from: "2026-12-05T14:47:03-03:00"
evidence: ["docs/remediation-plan-2026-12.md:176", "commit:c13a3d1519fb698e780ef8d473e9b8968196abd6"]
---

Memory Fabric v1.7.0 shipped from `c13a3d1519fb698e780ef8d473e9b8968196abd6` on December 5, 2026. P4.4 is closed. Candidate `977f4a4d44327902d590b0d8f1b056d1f0f466af` passed CI in PR #2. The merge changed the SHA and retained the candidate tree. PR and merged-commit CI each passed all 14 jobs. The real Git post-commit capture and POSIX Cursor hook tests passed on macOS with Python 3.11–3.14 in both runs. The Cursor decision's repaired citations passed CI evidence verification.

Built a fresh Windows wheel from a clean detached checkout of the merge commit before tagging. Local wheel SHA-256 `4a9d5b51d6d908205d956a7b49b859dbd909f475dd9449d1e23ec0486113a53f`. Core-only CLI and the missing-SDK diagnostic passed. On MCP 1.21.1 and 2.0.0, 21 smoke checks each passed. On MCP 1.27.2 and 2.3.0, 33 smoke checks each passed. The identical candidate tree passed 605 tests, one skip and 152 subtests on each full Windows SDK suite, with 85.84% and 85.93% coverage, respectively.

Pushing the annotated tag at the qualified SHA started Release run 47549374212. All 18 jobs passed and published to PyPI, GitHub Releases and the MCP Registry. The published PyPI wheel SHA-256 is `f9acf33e63e80402f7ad4ba50cdcb30885845dfc9bacc7f00f3d53b1d383bb69`. The original checkout kept its editable development environment and its three untracked December documents.
