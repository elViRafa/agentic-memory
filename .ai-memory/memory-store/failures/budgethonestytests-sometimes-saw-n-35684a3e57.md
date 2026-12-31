---
store_path: failures/budgethonestytests-sometimes-saw-n-35684a3e57
title: "BudgetHonestyTests sometimes saw 781 tokens of mandatory steering at budgets of "
summary: "BudgetHonestyTests sometimes saw 781 tokens of mandatory steering at budgets of 400 or 600, hiding expected evidence"
priority: medium
tags: [budget, failure, fix, test-isolation, windows]
schema_version: 1.3
last_updated: "2026-12-24T11:57:26-03:00"
valid_from: "2026-12-24T11:57:26-03:00"
occurrences: 1
error_signature: "budgethonestytests sometimes saw <n> tokens of mandatory steering at budgets of <n> or <n>, hiding expected evidence. earlier tests removed the session-level memory_fabric_home override and allowed the machine's global tier <n> to affect later packs."
---

## Occurrence 1 — 2026-12-24T11:57:26-03:00

**Error:**
BudgetHonestyTests sometimes saw 781 tokens of mandatory steering at budgets of 400 or 600, hiding expected evidence. Earlier tests removed the session-level MEMORY_FABRIC_HOME override and allowed the machine's global Tier 0 to affect later packs.

**Fix:**
Re-establish isolated MEMORY_FABRIC_HOME and diary-off via pytest monkeypatch per test. Reproduced all four assertions with disposable APPDATA and synthetic oversized directives before the fixture fix. The same nine tests and two subtests passed afterward. Keep unconditional steering intact.
