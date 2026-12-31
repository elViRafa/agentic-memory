---
store_path: failures/entropy-scanner-missed-an-5d8e081805
title: "Entropy scanner missed an unpadded 44-character Base64 credential with a slash a"
summary: "Entropy scanner missed an unpadded 44-character Base64 credential with a slash and corrupted an extensionless Windows artifact path"
priority: medium
tags: [failure, fix, redaction, security]
schema_version: 1.3
last_updated: "2026-12-05T08:18:06-03:00"
valid_from: "2026-12-05T08:18:06-03:00"
occurrences: 1
error_signature: "entropy scanner missed an unpadded <n>-character base<n> credential with a slash and corrupted an extensionless windows artifact path."
---

## Occurrence 1 — 2026-12-05T08:18:06-03:00

**Error:**
Entropy scanner missed an unpadded 44-character Base64 credential with a slash and corrupted an extensionless Windows artifact path.

**Fix:**
Preserve Windows separators in entropy candidates. Require readable filename evidence when an otherwise ambiguous slash-delimited candidate matches unpadded Base64 shape. Cover synthetic credentials and filesystem paths in the redactor and store write.
