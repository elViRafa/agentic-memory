---
store_path: architecture/remediation/v1-9-0-release
title: "Memory Fabric v1.9.0 released and Gate 3 sibling baseline verified"
summary: "Memory Fabric v1.9.0 is merged, tagged, released, and published across PyPI, MCP Registry, MCPB, and GitHub Releases"
priority: high
tags: [release, v1.9.0, pypi, mcp-registry, gate3]
schema_version: 1.3
last_updated: "2026-12-28T08:35:35-03:00"
valid_from: "2026-12-28T08:35:35-03:00"
evidence: [src/memory_fabric/version.py, CHANGELOG.md, server.json, README.md, ROADMAP.md]
---

Memory Fabric v1.9.0 is merged, tagged, released, and published across PyPI, MCP Registry, MCPB, and GitHub Releases.

Git & Releases:
- PR #4 (codex/p1-merge-ready -> main) merged at f5c327ec64d0983d56bd5fc62f4aa7f5419c3bc5.
- PR #5 (codex/release-1.9.0 -> main) merged at 30ee8522401f9a07d4f41516cdcbd373850e18f3. All 14/14 CI checks passed.
- release.yml run 52285443089 passed 18/18 jobs (tag v1.9.0, 12 OS/Python matrix jobs, build, build-mcpb, PyPI publish, MCP Registry publish, GitHub Release).
- Release notes at https://github.com/elViRafa/agentic-memory/releases/tag/v1.9.0 updated with Coordinated Upgrade Required warning and highlights.

Local Upgrade State (manual step remaining for user):
- Running Antigravity MCP server held C:\Users\rafael\scoop\persist\uv\tools\versions\memory-fabric\Scripts locked (os error 32) during uv tool install --force.
- After closing all MCP clients, run: `uv tool install --force --with mcp "memory-fabric==1.9.0"`
- Also retire stale legacy 1.4.6 shims (dated 2026-11-19) at C:\Users\rafael\.local\bin\ai-memory.exe and memory-fabric-mcp.exe.

Gate 3 PyPI 1.9.0 Read-Only Baseline (6 sibling repos):
- Controle-gastos: 212/0/0, eval PASS (100, 5/5 fixtures; priority_inflation advisory).
- GamePilgrimProgress: 177/0/0, eval PASS (99, 5/5 fixtures).
- notification-droid: 84/1/0, eval FAIL (100, blocked by approved-pix-alerts_evidence_broken).
- irglobal-app: 42/1/0, eval FAIL (92, blocked by workflow-status-backend-check_evidence_broken). Also found legacy SQLite index schema_version=2 (safely falls back; delete_index once upgrades to v7).
- app-calculo-ativos-exterior: 23/3/1, eval FAIL (95, blocked by android-public-launch-2027 and ir2027-seasonal-prep broken citations).
- search-sermons: 913/0/20, eval FAIL (87, blocked by retrieval_case_2, 4/5 fixtures).

Disposable-copy pilots (excluding .git/build artifacts) confirmed Controle-gastos and GamePilgrimProgress both retained 5/5 retrieval fixtures after verify --apply + dream --mode light.
