---
store_path: architecture/remediation/p1-independent-evidence
title: "Separate verifier exclusion when a review occupies review_status"
summary: "Local candidate on codex/p1-independent, based on 857ee4e"
priority: medium
tags: [p1, independent, review]
schema_version: 1.3
last_updated: "2026-12-27T17:38:03-03:00"
valid_from: "2026-12-27T17:38:03-03:00"
---

Local candidate on codex/p1-independent, based on 857ee4e. Use evidence_status: broken-evidence only to preserve simultaneous owner status. Reuse legacy marker on unreviewed notes, project the effective exclusion for retrieval and index, and invalidate existing generated views via evidence_pending_rebuild on new marks. Regenerate through Dream after review. Keep mandatory steering as safe stubs, preserve owner state on rewrites and guard marked promotion. Malformed or incomplete checks must not clear markers. Explicit empty-list withdrawal is not proof. Old readers may ignore the new fields. Test upgrade and rollback with compatible readers before merging or releasing.
