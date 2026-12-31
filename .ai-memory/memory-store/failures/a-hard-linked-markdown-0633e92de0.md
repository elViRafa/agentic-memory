---
store_path: failures/a-hard-linked-markdown-0633e92de0
title: "A hard-linked Markdown note in a disposable second project passed direct read ch"
summary: "A hard-linked Markdown note in a disposable second project passed direct read checks on Windows"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-25T16:48:45-03:00"
valid_from: "2026-12-25T16:48:45-03:00"
occurrences: 1
error_signature: "a hard-linked markdown note in a disposable second project passed direct read checks on windows."
---

## Occurrence 1 — 2026-12-25T16:48:45-03:00

**Error:**
A hard-linked Markdown note in a disposable second project passed direct read checks on Windows.

**Fix:**
Reject multiply linked regular files in direct path checks and index discovery, using os.stat when DirEntry lacks link counts. Added read/write, suggestion, search and task regression.
