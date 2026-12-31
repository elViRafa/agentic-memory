---
store_path: debt/eval-skipped-evidence-and-gates
title: "Evaluation can report skipped evidence as resolved"
summary: "The 2026-12-23 audit reproduced a skipped-evidence false pass on upstream 1.8.1"
priority: medium
tags: [eval, verify, coverage, priority-inflation]
schema_version: 1.3
last_updated: "2026-12-23T17:00:42-03:00"
valid_from: "2026-12-23T17:00:42-03:00"
evidence: [docs/field-audit-and-priorities-2026-12-23.md, src/memory_fabric/eval/_memory_checks.py, src/memory_fabric/eval/_shared.py, src/memory_fabric/storage/verify.py]
---

The 2026-12-23 audit reproduced a skipped-evidence false pass on upstream 1.8.1. The verifier places an unknown `repo:` alias in `skipped`. With that skipped-only shape the evaluator emitted `evidence_all_resolved`. The observed 1.7.1 evaluations also gave Controle-gastos 100/fail due to priority inflation at 31/149 while notification-droid scored 100/pass with a broken citation and no scored retrieval fixture. An absolute count of 24 high-priority notes fires the current priority gate in stores with at least eight notes.

After the Dream lifecycle patch, add explicit blocking reasons and resolved, broken, skipped, and untested coverage. Report missing retrieval fixtures as untested. Keep existing response fields usable and check that adding compliant notes does not hide a critical finding. Test unknown aliases, skipped-only evidence and both 100-point outcomes. The missing notification-droid path was a tracked file deleted in that working tree on the audit date. Recheck it before treating the citation as permanently broken.
