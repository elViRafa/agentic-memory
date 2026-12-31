---
store_path: architecture/remediation/december-acceptance-closure
title: "December 2026 acceptance closed on v1.7.1"
summary: "Memory Fabric v1.7.1 shipped from 1d8385c and all five Windows fleet workspaces passed offline Doctor, evidence verification, agent-rule sync, two empty upgrade previews, and no-save eval"
priority: medium
tags: [december-2026, release, acceptance, fleet, provenance]
schema_version: 1.3
last_updated: "2026-12-05T21:24:00-03:00"
valid_from: "2026-12-05T21:24:00-03:00"
evidence: [docs/improvement-plan-2026-12.md, docs/remediation-plan-2026-12.md, "commit:1d8385c366dbc92a9a8beeeecc58e9d6fd04354f"]
---

# December 2026 acceptance closure

Memory Fabric v1.7.1 shipped from 1d8385c and all five Windows fleet workspaces passed offline Doctor, evidence verification, agent-rule sync, two empty upgrade previews, and no-save eval. The retrieval pilot reached eight Doctor warnings and two consecutive light Dreams on a disposable copy created zero duplicate reviews. All 27 broken-evidence notes were repaired. The review of 136 high-priority notes kept 20 at high.

The published wheel peaked at 63.677 ms for warm semantic search, 134.666 ms for standalone sentence probes, and 106.449 ms for pre-parsed eval probes. Two workspace digests peaked at 236.300 ms and 222.843 ms with byte-for-byte baseline parity. Both supported MCP SDK majors passed 613 tests. All 14 merged-commit CI jobs and 18 release jobs passed.

The 576-note scale run used 553 retained notes and 23 synthetic notes. The exact December 4 corpus is still needed for an exact historical replay. Archive provenance and unpublished raw reports remain in the local evidence bundle. The two public plans record commands, results, and release links.
