---
store_path: architecture/decisions/phase-three-reviews-and-handoffs
title: "Keep review records outside recall and close handoffs by explicit scope"
summary: "Generated contradiction and prose proposals live in evals/reviews.json"
priority: medium
tags: [review, lifecycle, handoff, priority]
schema_version: 1.3
last_updated: "2026-12-04T14:10:46-03:00"
valid_from: "2026-12-04T14:10:40-03:00"
evidence: [src/memory_fabric/storage/review.py, src/memory_fabric/storage/close.py, src/memory_fabric/storage/hygiene.py, tests/test_phase_three_hygiene.py]
---

Generated contradiction and prose proposals live in evals/reviews.json. Atomic locked writes preserve legacy identities, bodies, and dispositions before their Markdown is retired. Normalized source pairs and detector kind deduplicate the pending view. Recall, contradiction detection, and generated map and eval paths ignore legacy queue artifacts. An explicit close list uses exact paths with existing role and valid-time guards. Automatic closure requires the same category and explicit lane, or an exact nested directory when both notes omit lane. Unlabeled top-level handoffs remain open with an advisory. New writes default to medium, and inherited high on completion or episodic entries falls to medium on rewrite unless protected or overridden.
