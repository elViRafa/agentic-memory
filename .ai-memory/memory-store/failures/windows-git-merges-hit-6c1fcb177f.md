---
store_path: failures/windows-git-merges-hit-6c1fcb177f
title: "Windows Git merges hit untracked .ai-memory/episodic.md after two passive captur"
summary: "Windows Git merges hit untracked .ai-memory/episodic.md after two passive captures more than two seconds apart"
priority: medium
tags: [capture, failure, fix, git, windows]
schema_version: 1.3
last_updated: "2026-12-05T08:35:36-03:00"
valid_from: "2026-12-05T08:35:36-03:00"
occurrences: 1
error_signature: "windows git merges hit untracked .ai-memory<path> after two passive captures more than two seconds apart."
---

## Occurrence 1 — 2026-12-05T08:35:36-03:00

**Error:**
Windows Git merges hit untracked .ai-memory/episodic.md after two passive captures more than two seconds apart.

**Fix:**
Exclude passive per-commit stores from immediate shared-map regeneration. Dreaming refreshes the episodic map. Lock the regression test to an elapsed debounce window by setting the interval to zero.
