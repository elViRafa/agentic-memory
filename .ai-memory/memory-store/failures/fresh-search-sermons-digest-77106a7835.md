---
store_path: failures/fresh-search-sermons-digest-77106a7835
title: "Fresh search-sermons digest launches repeatedly exceeded 500 ms. CLI imports loa"
summary: "Fresh search-sermons digest launches repeatedly exceeded 500 ms"
priority: medium
tags: [december-2026, failure, fix, performance]
schema_version: 1.3
last_updated: "2026-12-05T16:18:32-03:00"
valid_from: "2026-12-05T16:18:32-03:00"
occurrences: 1
error_signature: "fresh search-sermons digest launches repeatedly exceeded <n> ms. cli imports loaded unrelated command dependencies and the renderer repeated path checks."
---

## Occurrence 1 — 2026-12-05T16:18:32-03:00

**Error:**
Fresh search-sermons digest launches repeatedly exceeded 500 ms. CLI imports loaded unrelated command dependencies and the renderer repeated path checks.

**Fix:**
The December acceptance candidate shares digest flags with a lightweight parser and loads the Markdown renderer without bootstrapping storage or the viewer. Its traversal filters while enumerating and preserves output bytes. Both workspaces passed ten fresh launches before and after rollout.
