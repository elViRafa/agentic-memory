---
store_path: failures/macos-release-test-snapshots-c761f2b1d6
title: "macOS release test snapshots omitted all generated instructions when the tempora"
summary: "macOS release test snapshots omitted all generated instructions when the temporary workspace lived below /private"
priority: medium
tags: [agent-delivery, failure, fix, macos, release]
schema_version: 1.3
last_updated: "2026-12-14T07:44:50-03:00"
valid_from: "2026-12-14T07:44:50-03:00"
occurrences: 1
error_signature: "macos release test snapshots omitted all generated instructions when the temporary workspace lived below <path>"
---

## Occurrence 1 — 2026-12-14T07:44:50-03:00

**Error:**
macOS release test snapshots omitted all generated instructions when the temporary workspace lived below /private

**Fix:**
Filter private and .git components on paths relative to the test project root, not the absolute path. Run the fresh installation test with a private ancestor to reproduce this on every platform.
