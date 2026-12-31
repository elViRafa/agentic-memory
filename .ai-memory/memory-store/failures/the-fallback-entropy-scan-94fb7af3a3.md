---
store_path: failures/the-fallback-entropy-scan-94fb7af3a3
title: "The fallback entropy scan could replace long source paths, artifact filenames, a"
summary: "The fallback entropy scan could replace long source paths, artifact filenames, and URL locations with the redaction marker, corrupting memory evidence"
priority: medium
tags: [base64, failure, fix, paths, secret-redaction, urls]
schema_version: 1.3
last_updated: "2026-12-04T10:01:15-03:00"
valid_from: "2026-12-04T10:01:15-03:00"
occurrences: 1
error_signature: "the fallback entropy scan could replace long source paths, artifact filenames, and url locations with the redaction marker, corrupting memory evidence."
---

## Occurrence 1 — 2026-12-04T10:01:15-03:00

**Error:**
The fallback entropy scan could replace long source paths, artifact filenames, and URL locations with the redaction marker, corrupting memory evidence.

**Fix:**
Run key-value, known-token, and JWT detectors first, then use surrounding URL and filename context to recognize references in the generic entropy scan. Preserve standalone Base64, including slashes, plus signs, and padding. Keep regression coverage in tests/test_security.py for the URL false positive, source paths, and synthetic credentials.
