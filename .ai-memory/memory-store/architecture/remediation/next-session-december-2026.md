---
store_path: architecture/remediation/next-session-december-2026
title: "December 2026 remediation continuation"
summary: "The qualified fleet baseline is v1.7.0 (c13a3d1)"
priority: medium
tags: [handoff, december-2026, remediation, rollout]
schema_version: 1.3
role: handoff
lane: december-remediation
last_updated: "2026-12-05T16:48:09-03:00"
valid_from: "2026-12-05T08:50:25-03:00"
evidence: [docs/improvement-plan-2026-12.md, "docs/remediation-plan-2026-12.md:251", "commit:c13a3d1519fb698e780ef8d473e9b8968196abd6", "commit:da4e6384c9cf78cd5c3d63984733c78958cf2749"]
---

# December 5 continuation

The qualified fleet baseline is v1.7.0 (c13a3d1). The performance and retrieval-fixture changes are on codex/december-acceptance at da4e638 in the isolated worktree. Run evidence is in the sibling agentic-memory-december-evidence folder and the December remediation checkpoint.

- P2.2 semantic timing passed all 80 candidate samples. Real FastEmbed 0.9.1 maxima were 51.866 ms on Python 3.13.14 and 48.876 ms on Python 3.14.0, with one query embedding per warm call and ranking parity. Both live sentence probes hit the expected note and peaked at 108.199 ms. The historical 576-note criterion remains open. Retained snapshots and sampled Git history did not identify the exact corpus. The nearest snapshot had 578 notes including 32 legacy reviews and both probe paths passed.
- P4.3 passed. In the final ten-run series, search-sermons peaked at 205.469 ms and Controle-gastos at 165.130 ms. Each candidate stream matched the published CLI bytes.
- P3.4 installed four default retrieval fixtures through the candidate MCP tool. All twenty cases passed published v1.7.0 no-save eval. The search-sermons pilot cleared its 19 pending reviews and repaired 14 of 45 broken-evidence notes. The remaining 31 cite unavailable historical GPU/checkpoint captures, redacted artifact references without a provenance match, or an unavailable source. Use citation-ledger.json and search-sermons-final.json to see exact references. The OT1 Colab handoff retains its independent scope until a successor is backed by the run history.
- P3.3 repeat Dreams added zero duplicate review keys. Offline Doctor landed at 14/8 for search-sermons, 1/2 for Controle-gastos and 1/1 for notification-droid. GamePilgrimProgress was 8 and is tracked separately. The pilot count includes a legacy uppercase slug the writer rejects, high-priority inflation, numeric conflict heuristics, prose supersession and ADR placement, plus an actual PATH mismatch. The three downstream workspace previews and the pilot repeat preview are empty. See the checkpoint for package results and follow-up.

## Full improvement-plan status audit

The December plan remains open. P1.1–P1.4, P2.1, P2.3, P3.1, P3.2, P4.1, and P4.4 shipped in v1.7.0 and passed the recorded checks. P4.2 shipped and passed linked-repository tests with configuration. Controle-gastos and notification-droid each had zero live links when checked, and global directives were absent. Field Diary isolation passed. Historical Diary cleanup remains pending.

P0.0 remains open for the original checkout. The local main and its editable environment still report v1.5.0, with local work preserved. The tracking branch points to v1.7.0. The FastEmbed and digest timing fixes passed on local candidate da4e638, while the installed fleet still reports published v1.7.0. Both SDK-major candidate suites passed 607 tests each. The exact historical 576-note rerun remains unverified.

P3.3 and P3.4 remain partly accepted. The pilot still has 31 broken-evidence notes and 14 Doctor warnings against a limit of 8. The package repo, search-sermons and GamePilgrimProgress have a failing priority-inflation eval check. All five workspaces passed rule sync and recorded two empty upgrade previews after the remediation. The four default retrieval suites passed all 20 cases.
