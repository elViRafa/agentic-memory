---
store_path: architecture/decisions/hybrid-agent-instructions
title: "AGENTS.md-first instruction delivery"
summary: "Memory Fabric uses AGENTS.md for the shared protocol and synchronized project directives"
priority: medium
tags: [agents, sync-agents, compatibility]
schema_version: 1.3
last_updated: "2026-12-14T07:40:34-03:00"
valid_from: "2026-12-14T07:40:34-03:00"
---

Memory Fabric uses AGENTS.md for the shared protocol and synchronized project directives. Fresh projects use hybrid delivery and existing projects without a layout setting stay on legacy delivery. Claude Code and Cursor retain standalone files by default until validated in live clients. The CLI supports optional Claude imports and Cursor native discovery. Review handwritten root content before enabling additional imports. Migration preserves handwritten content, backs up affected paths, and writes the layout setting after verifying generated files. Copilot and Windsurf retain self-contained delivery. Codex prompt inspection verified that the protocol and a synthetic directive each reached the client once.
