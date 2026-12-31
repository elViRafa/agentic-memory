---
store_path: failures/on-windows-pytest-git-561c67cba9
title: "On Windows, pytest Git subprocesses failed with `error: missing config value GIT"
summary: "On Windows, pytest Git subprocesses failed with `error: missing config value GIT_CONFIG_VALUE_0` when the launching shell inherited a numbered Git configuration override with empty values"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-05T09:06:34-03:00"
valid_from: "2026-12-04T10:01:15-03:00"
occurrences: 2
error_signature: "on windows, pytest git subprocesses failed with `error: missing config value git_config_value_<n>` when the launching shell inherited a numbered git configuration override with empty values. direct git commands in the shell could still succeed."
---

## Occurrence 1 — 2026-12-04T10:01:15-03:00

**Error:**
On Windows, pytest Git subprocesses failed with `error: missing config value GIT_CONFIG_VALUE_0` when the launching shell inherited a numbered Git configuration override with empty values. Direct Git commands in the shell could still succeed.

**Fix:**
Remove `GIT_CONFIG_COUNT` in the PowerShell process that launches the local tests and retain `MEMORY_FABRIC_DIARY=0`. Scoped removal fixed the clean v1.5.0 baseline, and the final editable checkout passed 562 tests, one skip, and 149 subtests on the rerun.

## Occurrence 2 — 2026-12-05T09:06:34-03:00


Remove inherited GIT_CONFIG_COUNT and its numbered keys and values only from the PowerShell process used for pytest. Use a temporary GIT_CONFIG_GLOBAL and keep MEMORY_FABRIC_DIARY=0. The previously failing Git capture tests passed on the isolated rerun.
