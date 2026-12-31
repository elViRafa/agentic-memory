---
store_path: failures/expanded-ripgrep-scan-displaced-908021c346
title: "Expanded ripgrep scan displaced a literal regiao ativo target in 5/5 trials with"
summary: "Expanded ripgrep scan displaced a literal regiao ativo target in 5/5 trials with 499 accented distractors"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-25T18:11:28-03:00"
valid_from: "2026-12-25T18:11:28-03:00"
occurrences: 1
error_signature: "expanded ripgrep scan displaced a literal regiao ativo target in <n><path> trials with <n> accented distractors."
---

## Occurrence 1 — 2026-12-25T18:11:28-03:00

**Error:**
Expanded ripgrep scan displaced a literal regiao ativo target in 5/5 trials with 499 accented distractors.

**Fix:**
When capped, prioritize fixed-string paths then fill remaining slots from expanded matches. Path-only output avoids collecting full lines. Verified 5/5 recovered.
