---
store_path: failures/the-windows-python-n-15caa86813
title: "The Windows Python 3.14 CI launcher regression found stale filecmp results when "
summary: "The Windows Python 3.14 CI launcher regression found stale filecmp results when a CLI entry point changed with the same size and timestamp"
priority: medium
tags: [failure, fix]
schema_version: 1.3
last_updated: "2026-12-05T20:03:04-03:00"
valid_from: "2026-12-05T20:03:04-03:00"
occurrences: 1
error_signature: "the windows python <n>.<n> ci launcher regression found stale filecmp results when a cli entry point changed with the same size and timestamp."
---

## Occurrence 1 — 2026-12-05T20:03:04-03:00

**Error:**
The Windows Python 3.14 CI launcher regression found stale filecmp results when a CLI entry point changed with the same size and timestamp.

**Fix:**
Read the installed launcher and compare it with a fresh bounded read of the PATH entry point. Test the replacement with identical size and explicitly preserved modification time.
