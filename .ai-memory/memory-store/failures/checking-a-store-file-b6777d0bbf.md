---
store_path: failures/checking-a-store-file-b6777d0bbf
title: "Checking a store file against its entire resolved path rejected explicitly mount"
summary: "Checking a store file against its entire resolved path rejected explicitly mounted .ai-memory roots in the P1 recovery patch"
priority: medium
tags: [compatibility, failure, fix, retrieval, windows]
schema_version: 1.3
last_updated: "2026-12-24T11:51:42-03:00"
valid_from: "2026-12-24T11:51:42-03:00"
occurrences: 1
error_signature: "checking a store file against its entire resolved path rejected explicitly mounted .ai-memory roots in the p<n> recovery patch. the existing posix regression is skipped on windows."
---

## Occurrence 1 — 2026-12-24T11:51:42-03:00

**Error:**
Checking a store file against its entire resolved path rejected explicitly mounted .ai-memory roots in the P1 recovery patch. The existing POSIX regression is skipped on Windows.

**Fix:**
Use the configured memory root as the filesystem boundary, allowing the root itself to be mounted while rejecting symlinks and junctions underneath it. A disposable Windows junction reproduced the problem. Direct read, write, verified recovery, search and task round trips now pass for the mounted root, and links inside the store remain blocked.
