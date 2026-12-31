---
store_path: architecture/remediation/p1-merge-ready
title: "Gate 1 merge-ready PR #4 green with SQLite schema v7 in-place migration"
summary: "Gate 1 merge-readiness branch codex/p1-merge-ready (worktree C:\\Users\\rafael\\Projetos\\agentic-memory-p1-merge-ready, commits 4ad9044 and 5de4654 above 768c6fa) is green on Draft PR #4 (https://github."
priority: medium
tags: [p1, merge-ready, index, schema-v7, ci]
schema_version: 1.3
last_updated: "2026-12-28T08:04:59-03:00"
valid_from: "2026-12-28T08:04:59-03:00"
evidence: [src/memory_fabric/storage/index.py, src/memory_fabric/storage/verify.py, src/memory_fabric/storage/_shared.py, tests/test_acceptance.py]
---

Gate 1 merge-readiness branch codex/p1-merge-ready (worktree C:\Users\rafael\Projetos\agentic-memory-p1-merge-ready, commits 4ad9044 and 5de4654 above 768c6fa) is green on Draft PR #4 (https://github.com/elViRafa/agentic-memory/pull/4) targeting main (19cd09c).

Option B decision: Bumped derived SQLite index SCHEMA_VERSION from 6 to 7 in src/memory_fabric/storage/index.py. Migrating v3/v4/v5/v6 to v7 runs `UPDATE files SET rank_body_offset = NULL` instead of `DELETE FROM files` so sync_index re-projects derived status (broken-evidence, closed-without-successor) in place without triggering ON DELETE CASCADE on cached semantic embeddings. Older v6 builds opening a v7 index return None from _open and fall back safely without mutating the DB. Partial migrations remain resumable on retry.

Also fixed verify._invalidate_views EOF `\n---` / ValueError handling and switched Windows reparse-tag checks in _shared.py from `os.name == "nt"` to `sys.platform == "win32"` (fixing 4 Linux mypy attr-defined errors caught by GitHub Actions CI).

Verification: GitHub Actions run 52280841317 passed 14/14 jobs (ubuntu-latest, macos-latest, windows-latest x Python 3.11-3.14, lint/mypy, memory-drift), including all 3 native Linux symlink tests with 0 skips and coverage > 87%. Windows isolated venv (mcp==2.4.1, Python 3.14): 766 passed, 11 skipped, 275 subtests passed. Local WSL Ubuntu venv creation failed due to missing python3.12-venv (no system packages installed; covered by ubuntu-latest CI).

Version stays 1.8.1 for Gate 1; 1.9.0 bump is deferred to a separate post-merge Gate 2 release PR. Mixed-version Markdown readers/writers remain unsafe: coordinated single-build upgrades are still required across all clients. Sibling field adoption (Gate 3) remains separate and blocked on broken citations and owner adjudication.
