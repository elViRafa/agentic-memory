---
store_path: architecture/decisions/phase-four-mcp-sdk
title: "Phase 4 MCP SDK compatibility and diary attribution"
summary: "The optional MCP range is >=1.21.1,<3"
priority: medium
tags: [phase-four, mcp, sdk, diary, compatibility]
schema_version: 1.3
last_updated: "2026-12-04T15:54:26-03:00"
valid_from: "2026-12-04T15:54:26-03:00"
evidence: [pyproject.toml, src/memory_fabric/_mcp_sdk.py, src/memory_fabric/server.py, src/memory_fabric/diary/instrument.py, tests/test_mcp_compatibility.py]
---

The optional MCP range is >=1.21.1,<3. The published 1.0.0 wheel lacks FastMCP and the existing server failed to register on 1.21.0. The 1.21.1 and 2.0.0 floors passed 57 focused tests each. Full editable suites passed on 1.30.0 and 2.3.0 with coverage of 85.91% and 86.01%. A temporary wheel confirmed package discovery and the extra's metadata. A core-only virtual environment exercised the CLI and optional-server diagnostic.

The adapter uses FastMCP on 1.x and MCPServer on 2.x. Workspace URI resources use the SDK's absolute-path allowance for the existing encoded-cwd contract while retaining traversal and NUL checks. Field Diary attribution uses a request-local canonical value for MCP client info and the existing marker when context has no identity. The recorder recognizes Antigravity, Windsurf, Cline, and Claude Desktop. Both legacy and 2026-07-28 protocol modes were exercised where the SDK supports them.
