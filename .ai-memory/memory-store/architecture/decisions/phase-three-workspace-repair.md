---
store_path: architecture/decisions/phase-three-workspace-repair
title: "Run Cursor hooks and workspace repair through the editable engine"
summary: "Managed Cursor hooks call hook-run"
priority: medium
tags: [hooks, windows, upgrade, git]
schema_version: 1.3
last_updated: "2026-12-04T14:10:40-03:00"
valid_from: "2026-12-04T14:10:40-03:00"
evidence: [src/memory_fabric/client_hooks.py, src/memory_fabric/hook_runner.py, src/memory_fabric/storage/upgrade.py, tests/test_hooks_e2e.py]
---

Managed Cursor hooks call hook-run. On Windows the native PowerShell launcher passes stdin, JSON stdout, and the actual process exit code through cmd.exe, PowerShell, and Git sh. Stop checks the journal after an unsuccessful stale-index Dream and preserves intentional exit code 2. upgrade-workspace previews or repairs existing managed hooks, declared merge-driver registration, agent rules, and stale views. It processes immediate initialized child workspaces when requested. Stale Git and Cursor hooks were repaired in disposable fixtures with custom entries retained, and a second upgrade found zero work.
