# Memory Fabric

<!-- mcp-name: io.github.elViRafa/memory-fabric -->

[![CI](https://github.com/elViRafa/agentic-memory/actions/workflows/ci.yml/badge.svg)](https://github.com/elViRafa/agentic-memory/actions/workflows/ci.yml)

**File-first, local-first memory layer for MCP-compatible AI coding assistants.**

Memory Fabric gives AI tools like Claude Code, Cursor, and GitHub Copilot a consistent, project-aware context layer without locking you into one model, editor, cloud provider, or operating system.

Memory is stored as human-readable Markdown with YAML frontmatter. No vector database. No cloud account. No embeddings required.

---

## Features

- **MCP-native**: exposes memory tools through the standard Model Context Protocol
- **File-first**: Markdown files are the source of truth, inspectable and commit-ready
- **Local-first**: core reads and writes work offline
- **Store-first**: facts live in `memory-store/`, one per file; root maps (`architecture.md`,
  `decisions.md`, ...) are generated views rebuilt by Dreaming, never hand-written
- **Captures itself**: every git commit is recorded as episodic memory automatically —
  no agent cooperation required — via an opt-in post-commit hook
- **Git-native merge**: an optional custom merge driver lets two branches' memory merge
  as cleanly as their code, instead of conflicting on a shared timestamp line
- **Self-verifying**: memories can cite the file/line/commit they depend on; `ai-memory verify`
  flags citations that rotted
- **Learns from failure**: `write_failure_memory_tool` deduplicates repeat occurrences of
  the same error into one growing record instead of scattering near-duplicates
- **Secret-safe**: API keys and credentials are redacted before writing
- **Token-budget aware**: assembles context within limits; oversized episodic and other large notes in a query pack are truncated to a per-file share so one journal cannot monopolize the budget
- **Quality eval**: scores memory usefulness and Dreaming before/after results locally
- **Unicode-safe**: works with any human language
- **Graceful degradation**: works without `rg`, git hooks, or Dreaming configured

---

## Status

**v1.9.0 — evidence-based recall for coding agents.
[Live on PyPI](https://pypi.org/project/memory-fabric/).**
Core CLI and MCP tools work end-to-end. See [`ROADMAP.md`](ROADMAP.md) for what
shipped, what's in progress, and what's next.

Companion Agensi skill-pack versioning (private ops repo, no paid skill text here):
[`docs/companion-ops-versioning.md`](docs/companion-ops-versioning.md).

---

## Demo

![Memory Fabric CLI demo — init, write a memory, and a commit captures itself](docs/demo-cli.gif)

The CLI and self-capture flow: initialize a project, write a memory as a plain
Markdown file in your repo, and watch a `git commit` record itself as episodic
memory with no agent cooperation. The cross-tool moment — an agent writes memory
in one tool and a different tool reads it back — is storyboarded in
[`DEMO.md`](DEMO.md) for the full video.

---

## Privacy — no telemetry

Memory Fabric never sends data anywhere. There is no account, no cloud, no
analytics, no phone-home. The core read and write paths make no network calls at
all; the only optional network requests are a PyPI version-drift check and an
LLM-provider preflight, both of which you can turn off with `--offline`. Your
memory is plain Markdown in your own git history — it never leaves your machine
unless you push it.

An optional, **off-by-default** field diary can record operational counts on
your machine after you run `ai-memory diary approve`. That is not the session
journal, and it is not telemetry: nothing is transmitted. `MEMORY_FABRIC_DIARY=0`
is a kill switch. `ai-memory diary pack` builds a shareable folder under the
app data `field-packs/` directory (Windows: `%APPDATA%/memory-fabric/field-packs/`);
you copy that folder yourself. `ai-memory diary analyze` scores product signals
from a pack or the local diary. `ai-memory diary prune-ephemeral` reports project
IDs with one or two events. Review those counts, then use `--apply --project <id>`
for each project whose events you want to remove.

---

## Installation

### From PyPI (recommended)

Requires Python ≥ 3.11.

```sh
pipx install memory-fabric          # CLI only
pipx install "memory-fabric[mcp]"   # CLI + MCP server
```

Or with plain `pip` (inside a virtual environment):

```sh
pip install memory-fabric          # CLI only
pip install "memory-fabric[mcp]"   # CLI + MCP server
```

Zero-install one-off run (requires [`uv`](https://docs.astral.sh/uv/)):

```sh
uvx --from "memory-fabric[mcp]" memory-fabric-mcp   # starts the MCP server on stdio
```

### From GitHub (latest, pre-release)

```sh
# CLI only
pipx install "git+https://github.com/elViRafa/agentic-memory.git"

# CLI + MCP server
pipx install "memory-fabric[mcp] @ git+https://github.com/elViRafa/agentic-memory.git"
```

Or with plain `pip` (inside a virtual environment):

```sh
pip install "git+https://github.com/elViRafa/agentic-memory.git"          # CLI only
pip install "memory-fabric[mcp] @ git+https://github.com/elViRafa/agentic-memory.git"  # + MCP
```

### Upgrading

Because Memory Fabric is in active development, we recommend upgrading regularly:

1. **Upgrade the Package**:
   ```sh
   # If installed via pipx:
   pipx upgrade memory-fabric

   # If installed in a virtual environment via pip:
   pip install --upgrade "memory-fabric[mcp]"

   # If installed from GitHub (pre-release):
   pipx install --force "memory-fabric[mcp] @ git+https://github.com/elViRafa/agentic-memory.git"
   ```

2. **Refresh the MCP client config (uvx installs)**:
   If your client config launches the server via `uvx` (the default written by older
   `ai-memory install` runs), uv serves the build it cached the first time and never
   re-resolves an unpinned spec — restarting the client is **not** enough and can leave
   the server several releases behind without any signal. After upgrading, either:
   ```sh
   # Re-write the client config (now pins the exact installed version, or points
   # at the local memory-fabric-mcp binary when one sits next to the CLI):
   ai-memory install --client <your-client> --project

   # ...or drop the stale cached build so uvx re-resolves:
   uv cache clean memory-fabric
   ```
   `ai-memory doctor` warns when the local version drifts from the latest on PyPI or
   when a different `ai-memory` installation shadows this one on PATH.

3. **Restart MCP Clients**:
   After upgrading, restart your IDE (Cursor, VS Code) or assistant process (Claude Code) to ensure the client reloads the updated `memory-fabric-mcp` server.

4. **Refresh Local Projects (Optional)**:
   If you have projects initialized with older versions of Memory Fabric, navigate to the project directory and run:
   ```sh
   ai-memory init --install-hooks
   ```
   This will safely refresh starter templates and local git hook integration to the latest format without overwriting your existing memory markdown files.

> **Windows terminals**: the CLI emits UTF-8 (memory content legitimately contains
> em-dashes and bullets). Windows Terminal and PowerShell 7 render it out of the box;
> on legacy consoles (PowerShell 5.1 with an OEM code page) set `chcp 65001` or
> `PYTHONUTF8=1` if you see replacement characters.

Or clone and install in editable mode for local development:

```sh
git clone https://github.com/elViRafa/agentic-memory.git
cd agentic-memory
pip install -e .          # CLI only
pip install -e ".[mcp]"   # CLI + MCP server
```

---

## Quick Start

### 1. Initialize a project

```sh
ai-memory init
```

Creates `.ai-memory/` in the current directory with starter sections and a `.gitignore`.

### 2. Check health

```sh
ai-memory doctor
```

### 3. Evaluate memory quality

```sh
ai-memory eval
ai-memory eval --json
```

`eval` scores whether memories are useful for coding assistants. It checks section coverage, starter-template content, summary quality, metadata, retrieval readiness, and likely secrets.

If `.ai-memory/` exists, reports are saved under ignored local files:

```text
.ai-memory/evals/latest.json
.ai-memory/evals/latest.md
.ai-memory/evals/<timestamp>-memory.json
.ai-memory/evals/<timestamp>-memory.md
```

If `.ai-memory/` does not exist yet, eval prints a pre-init report only and creates no files.

### Reading a memory evaluation

Use `status` for automation. The CLI exits 1 for `fail` and 0 for `pass` or `warn`.
The rounded score summarizes weighted checks. A score of 100 can still fail.
The console and saved report show the decision and its reasons before the score.
JSON and `evaluate_memory_fabric_tool` keep the existing fields and add these fields.

- `blocking_reasons` lists checks that force failure. A single broken citation,
  failed required keyword or pack case, failed live posture check, or likely
  secret blocks regardless of store size. Scores below 60 also block.
- `advisories` lists other findings. Each finding uses the existing check
  fields, including `id`, `message` and `recommendation`. A check's own
  status describes that check. Its placement determines whether it independently blocks.
- `coverage.evidence` counts individual references. A resolved target exists.
  A stale line on an existing target adds an advisory. Broken targets failed
  verification. Unsupported links and unknown repository aliases are skipped.
  Checks that could not run, such as a Git invocation error, are untested.
  Zero references, partial verification and stale lines never earn
  `evidence_all_resolved`. The verifier's `checked_files` still counts files.
- `coverage.retrieval` gives `passed` and `failed` fixture counts and a
  `status` of `pass`, `fail` or `untested`. Missing or unusable fixtures
  are advisory at any store size. Automatic probes do not count as fixtures.

In a store of at least eight notes, a high-priority share of 50% or more
still blocks. A count of 24 or more on its own is advisory. To make the count
block too, use `ai-memory eval --strict-priority-count` or pass
`strict_priority_count=true` to `evaluate_memory_fabric_tool`. For example,
31 high-priority notes out of 149 trigger only an advisory by default.
Strict mode changes this count rule alone. Coverage gaps and count-only
advisories do not contribute to the score.


### 4. Query memory

```sh
ai-memory query "authentication"
```

### 5. Run maintenance (Dreaming)

```sh
ai-memory dream --mode light
ai-memory dream --mode deep
```

Dreaming creates a snapshot before maintenance. You can evaluate whether a Dreaming run improved memory quality:

```sh
ai-memory eval --dream latest
ai-memory dream --mode light --eval
```

Dream eval compares the pre-dream snapshot to current memory and reports score delta, changed files, improvements, and regressions.

---

## MCP Server — Install

One command per client. Safe to re-run: merges with your existing config, never
overwrites it, and backs up the original file if it can't be parsed.

### One-click install

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_Server-0098FF?style=flat-square&logo=visualstudiocode&logoColor=white)](vscode:mcp/install?%7B%22name%22%3A%22memory-fabric%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22--from%22%2C%22memory-fabric%5Bmcp%5D%22%2C%22memory-fabric-mcp%22%5D%7D)
[![Install in VS Code Insiders](https://img.shields.io/badge/VS_Code_Insiders-Install_Server-24bfa5?style=flat-square&logo=visualstudiocode&logoColor=white)](vscode-insiders:mcp/install?%7B%22name%22%3A%22memory-fabric%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22--from%22%2C%22memory-fabric%5Bmcp%5D%22%2C%22memory-fabric-mcp%22%5D%7D)
[![Install in Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](cursor://anysphere.cursor-deeplink/mcp/install?name=memory-fabric&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJtZW1vcnktZmFicmljW21jcF0iLCJtZW1vcnktZmFicmljLW1jcCJdfQ==)

These call `uvx --from "memory-fabric[mcp]" memory-fabric-mcp` under the hood — same
canonical invocation as `ai-memory install`, just without the CLI step. Requires
[`uv`](https://docs.astral.sh/uv/).

| Client | Command |
|---|---|
| Claude Code | `ai-memory install --client claude-code` |
| Claude Desktop | `ai-memory install --client claude-desktop` |
| VS Code | `ai-memory install --client vscode` |
| Cursor | `ai-memory install --client cursor` |
| Windsurf | `ai-memory install --client windsurf` |
| Codex | `ai-memory install --client codex` |
| Antigravity | `ai-memory install --client antigravity` |
| Gemini CLI | `ai-memory install --client gemini-cli` |
| Cline | `ai-memory install --client cline` |
| All detected clients | `ai-memory install --client all` |

Add `--project` to write project-scoped config instead of the global/user config
(where the client supports it). Add `--dry-run` to preview the change as a unified
diff without writing anything. Add `--uninstall` to remove only the memory-fabric
entry, leaving everything else in the file untouched.

### Available MCP Tools

| Tool | Description |
|---|---|
| `initialize_memory_fabric_tool` | Create `.ai-memory/` scaffolding in a project |
| `read_combined_context_tool` | Load Tier 0 directives + prioritized memory within token budget |
| `read_section_tool` | Read a single memory section by name |
| `keyword_search_tool` | Search indexed memory with ripgrep or Python fallback |
| `context_for_task_tool` | Pack task evidence and report read references and budget guidance |
| `write_local_memory_tool` | Update steering sections (`framework-rules`, `ubiquitous-language`) only. Writing facts or root maps is **rejected** (store-first) — root maps are generated from `memory-store/`; use `write_memory_store_tool` |
| `propose_memory_patch_tool` | Preview proposed memory changes without applying |
| `dream_tool` | Run memory maintenance / consolidation (--mode light|deep) |
| `prepare_dream_payload_tool` | Prepare candidate snapshot and return consolidation prompt for client-driven dreaming |
| `apply_dream_results_tool` | Apply LLM consolidated JSON output to candidate snapshot and save changes |
| `evaluate_memory_fabric_tool` | Evaluate local memory quality |
| `evaluate_dream_quality_tool` | Evaluate a Dreaming run against a snapshot |
| `write_memory_store_tool` | Write a memory file to a semantic store path (e.g. `architecture/decisions/auth`); accepts an optional `evidence` citation list |
| `read_memory_store_tool` | Read a single memory-store file by its semantic path |
| `list_memory_store_tool` | List files in the memory store, optionally filtered by prefix/tags |
| `delete_memory_store_tool` | Remove a memory-store file by its semantic path |
| `write_session_journal_tool` | Append a timestamped session journal entry (episodic memory) |
| `write_failure_memory_tool` | Record an error → fix pair; repeat occurrences of the same error accumulate onto one entry |

---

### Read a search hit or task passage

Granular search hits keep their `store:topic/deploy` label and include `cwd` and
`store_path`. In task results, look up the existing section label in
`store_references`. For example, the value at `store_references["store/topic/deploy"]`
can go straight to `read_memory_store_tool`.

```json
{"cwd": "/work/example", "store_path": "topic/deploy"}
```

Use both fields together. With opt-in linked recall, the same semantic path can
exist in two projects. A literal `store/` directory can also exist. Direct reads
prefer the exact path and preserve the close notice on superseded notes.
Display labels never redirect writes.

### Choose a replacement for a missing read

```sh
ai-memory --cwd /work/example --json store read topic/deploys
```

```json
{
  "code": "memory_store_not_found",
  "message": "Memory store file not found: topic/deploys",
  "suggestions": ["topic/deploy"],
  "retry_from": "topic/deploys"
}
```

The CLI exits 1. Without `--json`, it prints the error and choices on stderr.
MCP keeps `isError: true` and carries the JSON in the error text after any SDK
prefix. Suggestions use current notes in the requested project only. Exact
names rank ahead of similar names, with at most three choices. An unrelated
path can have no suggestions.

After choosing a replacement, use the same project and supply both paths.

```sh
ai-memory --cwd /work/example store read topic/deploy --retry-from topic/deploys
```

```json
{"cwd": "/work/example", "store_path": "topic/deploy", "retry_from": "topic/deploys"}
```

The reader verifies that the original is still missing and that the selection is
still a suggestion. It rejects stale selections. An ordinary successful read
without `retry_from` remains valid and does not count as a recovery.

### Retry a task with more room

`ai-memory retrieve` and `context_for_task_tool` report `mandatory_steering_tokens`
for the complete always-on text. Required steering stays intact even when it
exceeds the request. A `budget_limited` result includes `suggested_retry_budget`.
Repeat the same request with that value as `--max-tokens` or MCP `max_tokens`.
The packer checks the first eligible passage against the new per-file cap and
total budget. The estimate assumes unchanged files and settings. A `no_match`
result has no retry recommendation.

`matched` means at least one current passage fit. The first eligible passage
can be a different note from the one needed, or a historical lead when no
current candidate qualified. Check the canonical reference, the text of the
excerpt and any supplementary passages. A larger budget can fit another
ranked source. It cannot retrieve a source that did not qualify.

With Field Diary consent, `diary analyze` reports `signals.retrieval_counts`
per project and in the rollup. It counts direct reads, failures, missing reads,
verified recoveries, budget limits and genuine misses. These counters contain
no paths or queries. A recovery counts a successful verified retry, even if a
different process made the initial request.

### Verification and review ownership

Read-only evaluation reports citation failures without changing eligibility.
Applied verification still uses `review_status: broken-evidence` on unreviewed
notes. When an owner review already occupies that field, verification records
`evidence_status: broken-evidence` separately. Either marker excludes guidance.
Direct reads remain available for inspection. Promotion carries citations
and rejects marked sources and retired or conflicting destinations. A closure
timestamp without a successor yields a historical pointer.

Resolve the citations and run `ai-memory verify --apply` to clear an exclusion.
Missing, malformed and skipped checks cannot establish recovery. An explicit
`evidence: []` in frontmatter withdraws citations and does not validate a claim.
Applied verification marks affected existing generated views
`evidence_pending_rebuild: true` and retries incomplete invalidation on later
applied checks. An affected map can temporarily hide unrelated entries. If the
map also has manual edits, Dream leaves it withheld and warns. Review the edits
against the source notes, preserve approved additions in separate store entries
and reconcile the map before rebuilding. Never copy the old map into guidance.
Verification cannot retroactively identify obsolete claims copied into prose.
Generated maps keep navigation labels for stale historical leads. Task packs
can include those labeled leads alongside current results.

### Upgrade and rollback

Use one build for every reader and writer of a shared store. Old readers can
ignore exclusions. Old writers can erase owner decisions or republish claims.
Check executable paths and installed code as well as versions, since multiple
development builds may report the same version.

1. Pause clients, scheduled jobs and hooks. Save a complete restorable baseline
   of the store, source revision, configuration and installations.
2. Upgrade CLI, MCP servers and library consumers together. Restart long-lived
   processes. On first open, the derived SQLite index automatically migrates to
   schema v7 and re-projects existing rows in place (preserving cached
   embeddings). For forced rebuilds or rollback recovery with clients stopped,
   run
   `python -c "from memory_fabric.storage.index import delete_index; delete_index('.')"`.
   The next indexed request repopulates it.
3. Inspect `ai-memory verify`, then apply reviewed findings. Resolve unreadable
   paths and retry any interrupted run. Preview Dream before applying it.
   Inspect generated maps and both startup modes, then recheck known queries,
   exclusions and owner decisions before reopening access.
4. If any older writer runs, pause again and compare owner state with the
   baseline. A rebuild cannot recover a lost decision. To downgrade, reconcile
   intervening work and restore a complete compatible baseline, including
   removal of later additions. A Dream rollback overlays snapshot files and
   can leave newer files in place. Recheck evidence and keep unsafe readers
   offline until the restored data passes review.

## Agent instructions and compatibility

New projects use the **hybrid** layout. Memory Fabric builds `AGENTS.md` from its protocol and the project's steering directives. Existing installations without a layout setting keep the **legacy** layout during reinitialization, bootstrap, upgrade and hook runs.

| Client | Hybrid default | Optional delivery |
|:---|:---|:---|
| Codex and other native readers | Root `AGENTS.md` | — |
| Claude Code | Standalone `CLAUDE.md` | `claude=import` |
| Gemini CLI | `GEMINI.md` importing `@AGENTS.md` | `gemini=standalone` |
| Cursor | Compact rule and directives in `.cursor/rules/` | `cursor=native` |
| GitHub Copilot | Standalone `.github/copilot-instructions.md` | — |
| Windsurf | Standalone `.windsurf/rules/` | — |
| Generic clients | `.agents/rules/` and `.agents/skills/` | — |

Claude and Cursor retain compatibility files pending real-client validation. Fresh installs with handwritten root instructions use standalone Gemini delivery to avoid sharing them implicitly.

### Migrate an existing project

Use the same options for preview and application. Omit both `--delivery` options to retain conservative defaults.

```sh
ai-memory sync-agents --layout hybrid --delivery claude=import --delivery cursor=native --check
ai-memory sync-agents --layout hybrid --delivery claude=import --delivery cursor=native
ai-memory sync-agents --check
ai-memory doctor
```

A preview writes nothing and exits 1 for pending changes or conflicts. Imports load the entire root document. If prompted, review handwritten rules and add `--accept-shared-content` only after confirming the affected clients should see them. Resolve conflicting imports or customized rule files separately.

Commit the generated files and layout configuration together. The CLI persists choices under `[agents]` and `[agents.delivery]` in `.ai-memory/config.toml`. Return to legacy outputs with `ai-memory sync-agents --layout legacy`. Saved overrides remain available for later hybrid migration. Explicit migrations report a private ZIP backup containing original files and a list of paths that were absent.

Keep handwritten instructions outside managed markers. Run `ai-memory upgrade-workspace` to refresh previously installed managed hooks.

### Project Directives (v1.1)

Beyond the package's own protocol instructions, you can define **project directives** — hand-curated development guidelines shared by every AI agent working on the repo. A directive is simply a root section file `.ai-memory/<name>.md` with `role: steering` frontmatter (like the built-ins `framework-rules` and `ubiquitous-language`), plus two optional boolean routing keys:

| Key | Meaning | Default |
|:---|:---|:---|
| `sync` | include the directive in the per-tool files generated by `sync-agents` | `true` |
| `context` | inject the directive as Tier 0 into `read_combined_context` | `true` for the built-ins; `false` for user directives (file-reading agents already get the synced copy) |

Every synchronized directive is embedded in the root document and each active standalone delivery. Import clients receive it through the root document, even without MCP. Removing the last synchronized directive removes managed directive blocks and generated directive files.

Initialization compiles these files immediately. Sync inserts a managed block into an existing AGENTS.md and preserves text outside its markers. Use `ai-memory sync-agents --clean-legacy` to remove exact copies of older generated templates.

`ai-memory upgrade-workspace --dry-run` previews repairs to managed hooks, merge-driver registration, agent rules, and stale views. Omit `--dry-run` to apply the repairs. `--scan-dir <parent>` checks initialized immediate child workspaces.

For CI, `ai-memory sync-agents --check` is a drift gate: it writes nothing and exits 1 when any generated file is out of date. `ai-memory doctor` additionally warns when the always-loaded context surface exceeds its token budget (default 3000, `MEMORY_FABRIC_DIRECTIVE_BUDGET`), when a hand-edited steering file contains something that looks like a secret, and when a stale pre-1.1 fabric block sits outside the managed markers.

For full details on the architecture, see [`AGENTIC_ARCHITECTURE.md`](AGENTIC_ARCHITECTURE.md).

### Why this matters

Without these instruction files, agents will often explain they "don't use MCP tools automatically," or worse, they will write memory markdown files directly using native file-system tools—bypassing secret scanning, token budgeting, and background Dreaming management.

By simply running `ai-memory init`, you get zero-configuration, plug-and-play capability across the entire agent ecosystem.

---

## Using Memory Fabric in Other Projects

You can use a single installed instance of Memory Fabric across all your coding projects:

1. **Scaffold the target project**:
   Navigate to your target project's root folder and initialize it:
   ```sh
   cd /path/to/other-project
   ai-memory init --install-hooks
   ```
   This automatically creates `.ai-memory/`, deploys the **Agentic Architecture** rule files, sets up `.gitignore`, and installs the git post-commit hooks.

2. **Global MCP Configuration**:
   Verify your AI assistant's configuration points to your globally installed `memory-fabric-mcp` executable. The MCP tools automatically parse and use the active project's path passed by the assistant as the `cwd` argument, enabling a single global MCP server registration to support all your local workspaces.

---

## Project Memory Layout

Memory Fabric is **store-first**: `memory-store/` is the only place agents write facts by
hand, one fact per file. The root map files (`architecture.md`, `decisions.md`, `debt.md`,
`schemas.md`, `index.md`) are **generated views** rebuilt by Dreaming from their matching
`memory-store/<category>/` subtree — never edit them directly, they carry `generated: true`
frontmatter and a hand edit gets folded back into the store for review on the next Dream.
The exception is the steering tier: any root section with `role: steering` frontmatter
(the built-ins `framework-rules.md` and `ubiquitous-language.md`, plus any project
directives you create) is hand-curated — humans and agents may edit these files directly
(review via MR). The built-ins are always loaded into context in full, never generated
and never evicted by the token budget; user directives default to `context: false` and
reach agents through the `sync-agents` per-tool files instead.

```text
.ai-memory/
|-- index.md                  # generated discovery index
|-- architecture.md           # generated map of memory-store/architecture/
|-- schemas.md                # generated map of memory-store/schemas/
|-- decisions.md              # generated map of memory-store/decisions/
|-- debt.md                   # generated map of memory-store/debt/
|-- ubiquitous-language.md    # hand-curated steering directive (always loaded)
|-- framework-rules.md        # hand-curated steering directive (always loaded)
|-- memory-store/             # the source of truth — one fact per file
|   |-- index.md              # generated store-wide index
|   |-- architecture/...
|   |-- decisions/...
|   |-- debt/...
|   |-- schemas/...
|   |-- failures/<slug>.md    # error -> fix pairs, deduplicated by normalized signature
|   |-- episodic/<date>.md    # agent-written session journals
|   `-- episodic/commits/<date>/<short-hash>.md  # one passively captured commit each
|-- evals/       # ignored local quality reports
|-- snapshots/   # ignored rollback baselines
|-- private/     # ignored personal notes + session markers
`-- .gitignore
```

All memory files use YAML frontmatter:

```markdown
---
store_path: architecture/decisions/auth-service
summary: "One-line fallback used when the file exceeds the token budget."
priority: high
tags: [api, auth]
schema_version: "1.3"
last_updated: 2026-06-01T12:00:00-04:00
evidence: [src/auth.py:42, "commit:abc1234"]
---

Your memory content here.
```

The optional `evidence` field lets a memory cite a file, `file:line`, `commit:<hash>`,
or another memory using `store:<path>`. Run `ai-memory verify` (or `verify --check`)
for a read-only report. Missing targets fail the check. A line past the end of an
existing file is advisory, and the memory remains eligible for recall.

---

## Capture Reliability

Agent instruction files get an agent to *read* memory reliably at session start, but
writes are less consistent — a long session can compress away the instructions, and some
clients never load a rules file at all. Two mechanisms close that gap without depending
on any agent's cooperation — **commit, and the project brain updates itself; end a
session without a journal, and the Stop hook blocks it.**

**Passive capture.** With `ai-memory init --install-hooks`, every commit is recorded as
episodic memory automatically:

```sh
ai-memory capture              # capture HEAD (this is what the post-commit hook runs)
ai-memory capture --commit abc1234
```

Each capture writes one file per commit at
`memory-store/episodic/commits/<date>/<short-hash>.md`, with `source: passive-capture`
and `review_status: pending` frontmatter — reviewable, and distinct from agent-written
journal entries. It's idempotent per commit hash, needs no LLM, and is the raw material
the next `ai-memory dream` consolidates or extracts facts from.

One file per commit rather than one shared file per day is what keeps the tree
mergeable. Capture runs *after* the commit, so the record for commit N can only be
committed by commit N+1 — it is always sitting uncommitted in between. A shared day file
would therefore be a tracked, modified file at all times, and git refuses to merge into
one (`error: Your local changes to the following files would be overwritten by merge`)
*before* any merge machinery runs — including the semantic merge driver that would have
resolved it. A distinct new file per commit is untracked instead, which git merges
straight over, and two developers can never write the same path.

Noise commits (merges, `[bot]` authors, `chore:`/`style:`/`ci:`/`build(deps)`
prefixes, lockfile-only changes) are skipped by default — audibly, with a
`skipped_reason` and a `--no-filter` opt-out, never silently — and `ai-memory dream
--mode deep` folds commit records older than 14 days into weekly summaries so
`episodic/commits/` never grows unbounded. See [`ROADMAP_CAPTURE_HOOKS.md`](ROADMAP_CAPTURE_HOOKS.md)
for the full design.

**Session-end enforcement.** `ai-memory session-start` marks when a session began;
`ai-memory guard-journal` exits non-zero (reason on stderr) if `write_session_journal_tool`
hasn't been called since. `ai-memory install --client <claude-code|gemini-cli|codex>
--with-hooks` wires this in automatically — SessionStart marks the session and injects a
short context reminder, Stop blocks ending the session until the journal exists, and a
pre-compaction event runs a non-blocking local consolidation checkpoint. `ai-memory
status` reports local capture stats (last journal, commit captures, memories written in
the last 7 days) so you can see whether capture is actually happening.

**Proof, not just a claim.** `scripts/capture_rate_benchmark.py` scripts a fully
non-cooperative simulated agent — one that never calls `write_session_journal_tool` on its
own — through 20 sessions in each mode:

| Mode | Sessions journaled | Commit capture rate |
|---|---|---|
| Instructions-only (no hooks) | 0 / 20 (0%) | 20 / 20 (100%) |
| Hooks enabled (`guard-journal` enforced) | 20 / 20 (100%) | 20 / 20 (100%) |

Passive commit capture holds at 100% either way, since it runs off the git post-commit
hook, not the client-side session hooks. Session journaling goes from 0% to 100% only once
the Stop hook is wired in — a mechanism proof (the enforcement primitive cannot be silently
skipped), not a statistical study of real-world agent compliance, which is separate,
larger benchmark work (see `ROADMAP.md` Phase 5). Reproduce it yourself:
`python scripts/capture_rate_benchmark.py --sessions 20`.

**Failure memory.** The highest-signal category for a coding agent — "I hit this exact
error before, here's what fixed it":

```sh
ai-memory failure --error "KeyError: 'user_id' in handlers.py:12" --fix "Added a default value."
```

The error text is normalized (paths and line numbers stripped) into a stable signature,
so a repeat of the *same kind* of error accumulates onto one growing
`memory-store/failures/<slug>.md` entry — with an `occurrences` counter — instead of
scattering into near-duplicate files.

---

## Git-Native Trust

Two capabilities that only exist because memory lives in the same git repo as the code
it describes — no vector-database or cloud memory product can offer either.

**Semantic merge driver.** Two branches that each append new facts to the same store file
used to conflict on the shared `last_updated` line even when the actual content additions
never overlapped. `ai-memory init --merge-driver` registers a custom driver that resolves
the shapes team memory actually produces, and falls back to git's own textual merge for
anything it can't safely resolve — never worse than not having it installed.

```sh
ai-memory init --merge-driver
```

What it merges, in order of preference:

| Change shape | Resolution |
|---|---|
| Frontmatter only | Tags union, more urgent priority wins, later `last_updated` wins |
| Generated views (`index.md`, `failures.md`, and the other root maps) | Union — never a conflict; they're rebuilt from `memory-store/` by the next Dreaming run anyway |
| Both branches appended new facts | Both kept, near-duplicate lines dropped |
| Both branches wrote different `##` entries (two agents journaling the same day) | Merged block by block |
| The same `##` entry rewritten on both sides | Deferred to git's textual merge — a real disagreement, so a human picks |

This writes `.ai-memory/**/*.md merge=memory-fabric` to `.gitattributes` (committed and
shared) and registers the driver command in local `git config` (per-clone by git's own
design).

**Teams: the per-clone half is the part that bites.** `.gitattributes` travels with the
repo, but the driver command does not — a teammate who clones and merges without
registering it gets ordinary textual conflicts in `.ai-memory/`, with nothing to explain
why. Two things close that gap: `ai-memory doctor` warns when a clone declares the driver
but hasn't registered it, and any `ai-memory init` in such a clone registers it
automatically.

**Already mid-merge?** You don't have to redo the merge — `resolve-conflicts` applies the
same resolution to the conflict git already recorded, and stages what it resolves:

```sh
ai-memory resolve-conflicts
# resolved: .ai-memory/failures.md, .ai-memory/memory-store/episodic/2026-07-28.md
git commit
```

It exits non-zero and leaves the file untouched — conflict markers and all — for anything
that needs a human, so it's safe to run on a whole conflicted merge.

**Self-verifying citations.** Use `ai-memory verify --apply` to stamp or clear
`broken-evidence` and `stale-line` review markers based on the current citations.

Evaluation and `verify --check` report findings without changing eligibility.
A replacement that omits `evidence` inherits the citations. If they were marked
broken, editing the note or changing the citations keeps it excluded until
a complete applied check clears the marker. Use an explicit `evidence: []`
only when intentionally withdrawing all citations. Withdrawal does not verify a claim.
Direct reads remain available for inspection. A closure line in the returned text
is for display and does not establish review state.

After changing verification state, preview Dream and review the regenerated
maps and indexes before applying them. Older generated summaries can remain
visible until rebuilt. Newly generated views retain navigation to marked notes
without copying their claims. Check every delivered passage, including secondary
results, against outstanding verification findings before using it as guidance.

---

## Global Memory

Developer-level preferences that apply across all projects are stored at:

| Platform | Path |
|---|---|
| Windows | `%APPDATA%\memory-fabric\global\` |
| macOS | `~/Library/Application Support/memory-fabric/global/` |
| Linux | `$XDG_CONFIG_HOME/memory-fabric/global/` |

`global/directives.md` is **Tier 0**: it is always loaded fully, bypassing token budgeting.

---

## CLI Reference

```text
ai-memory [--cwd <path>] [--json] [--debug-llm] <command>

Commands:
  init            Create .ai-memory/ scaffolding (--install-hooks, --merge-driver)
  bootstrap       Preview steering drafts from repository files (--apply to fill starters)
  status          Show memory status and capture stats
  doctor          Validate memory files and environment
  verify          Check evidence citations (--check by default, --apply to update markers)
  failure         Record an error -> fix pair (--error, --fix, --tags)
  merge-driver    Git merge driver backend (invoked by git itself, not for direct use)
  resolve-conflicts  Resolve conflicted .ai-memory files of an in-progress merge (--all)
  capture         Record a commit as episodic memory (--commit, default HEAD)
  session-start   Mark session start (for client SessionStart hooks)
  guard-journal   Exit non-zero if no session journal was written (for client Stop hooks)
  install         Configure an MCP client to use memory-fabric (--client <name|all>)
  eval            Score memory quality or Dreaming quality
  bench           Coding-memory benchmark: memory-on vs memory-off retrieval
  dream           Run memory maintenance (--mode light|deep)
  migrate         Split legacy hand-written sections into store entries (--dry-run, --section, --no-llm)
  query           Search memory (--include-related to search linked repositories)
  retrieve        Pack task-specific context (--include-related to recall linked notes)
  digest          Summarize recent memory (--since 7d, --out PATH)
  view            Generate the offline HTML memory viewer
  store           CRUD operations on semantic memory store
  sync-agents     Regenerate agent instruction files from canonical templates
  global init     Create the user-wide Tier 0 directives file
  sync-global     Preview local-to-global promotions
  rollback        Restore from a snapshot (--to <name>, or --list to discover valid names)
  clean           Prune old snapshots/candidates (--keep-snapshots, --keep-candidates, --dry-run)
  diary           Local field diary (approve|revoke|mute|unmute|status|checkpoint|pack|analyze|wipe) — off by default, never sent
```

For linked repositories, set `related_repos = ["../Controle-gastos"]` in
`.ai-memory/config.toml`. An explicit alias such as
`related_repos = { finance = "../Controle-gastos" }` lets you cite
`repo:finance/docs/webhook.md:12` in evidence. Opt in with
`ai-memory query "mobile notification relay" --include-related`.

Eval examples:

```sh
ai-memory eval
ai-memory eval --json
ai-memory eval --llm-review
ai-memory eval --dream latest
ai-memory eval --dream memory-20260601T140000_0400
```

Optional LLM review is never enabled by default. When requested, deterministic local scores remain the source of truth; LLM notes are secondary and inputs are sanitized before review.

```sh
ai-memory bench
ai-memory bench --json
ai-memory bench --fixture . --suite .ai-memory/evals/bench.yaml
```

`bench` scores whether later-session questions recover earlier decisions (memory-on vs an empty store). The built-in fixture and methodology live in [`benchmarks/coding-memory/`](benchmarks/coding-memory/README.md). No LLM is required.

Built-in fixture (2026-08-15, `ai-memory bench`):

| Task | Memory-on recall | Memory-off recall |
|---|---:|---:|
| TOT_LOCAL CAD vs system columns | 1.00 | 0.00 |
| `test_*.py` naming | 1.00 | 0.00 |
| No Django REST Framework | 1.00 | 0.00 |
| `urnas_add_pos_calc` PRD 0008/0009 reversal | 1.00 | 0.00 |
| **Mean / lift** | **1.00** | **0.00 (lift 1.00)** |

---

## LLM Configuration & MCP Sampling

Memory Fabric uses Large Language Models (LLMs) to perform semantic memory consolidation (Dreaming) and qualitative evaluation. You can configure this in two ways: via direct environment variables or via zero-config **MCP Sampling**.

### Resolution Precedence

When an operation requires an LLM, Memory Fabric resolves the provider in the following order:

1. **Direct LLM Provider**: Uses direct API calls if `MEMORY_FABRIC_LLM_PROVIDER` is set in the environment along with the corresponding API keys.
2. **Native MCP Sampling**: If no direct provider is set (or configured keys are missing) AND the command is executed within an active MCP session where the parent agent supports sampling, Memory Fabric delegates the LLM call to the agent itself.
3. **Graceful Local Fallback**: If neither is available, it degrades gracefully to local, deterministic regex-based deduplication without semantic synthesis.

### Using MCP Sampling in Dreaming

MCP Sampling allows Memory Fabric to run semantic Dreaming and evaluations **without configuring any local API keys or provider environment variables**. Instead, it uses the host client's (e.g. Claude Code) native LLM connection.

#### How It Works
1. When your AI assistant calls the `dream_tool` or `evaluate_memory_fabric_tool` via MCP, the Memory Fabric server checks if the client session supports sampling capabilities.
2. If supported and no direct provider is configured, the server sends a `create_message` request back to the client.
3. The client assistant executes the LLM reasoning under the hood and returns the consolidated memory JSON or evaluation notes.

#### Key Benefits
- **Zero-Config:** No need to configure or expose `GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY` to the background MCP server process.
- **Unified Context:** The consolidation uses the same model and settings configured in your main coding assistant.

> [!IMPORTANT]
> **CLI Limitation:** MCP Sampling relies on an active client-server session. Since the standalone terminal CLI (`ai-memory`) runs outside of an MCP client, running `ai-memory dream` from the command line **cannot** use MCP Sampling. To use LLM-based consolidation via the CLI, you must configure a direct LLM provider.

### Client-Driven / Split-Tool Dreaming (Avoiding Deadlocks & Timeouts)

In some sequential/blocking MCP client environments (like IDE extensions or agentic loops), executing a nested MCP Sampling request (`create_message`) while the client is waiting for a tool response can lead to a JSON-RPC deadlock or execution timeouts.

To completely avoid this re-entrancy issue, Memory Fabric provides a client-driven split-tool dreaming protocol:

1. **Prepare Payload**: The agent/client first calls `prepare_dream_payload_tool`. This returns a `consolidation_prompt` and a `candidate_store` ID, but performs no blocking LLM reasoning.
2. **Execute Locally**: The client uses its own local LLM connection/context to execute the returned `consolidation_prompt` and captures the raw JSON output.
3. **Apply Results**: The client sends the raw LLM JSON response back by calling `apply_dream_results_tool(candidate_store=..., llm_response=...)`. Memory Fabric parses the response, applies the consolidated changes to the candidate folder, and saves the new memory states.

### Direct LLM Providers Configuration

To use the CLI with LLMs, or to bypass MCP Sampling with a specific provider, set the following environment variables:

| Provider | Environment Variables | Notes |
|---|---|---|
| **Gemini** | `MEMORY_FABRIC_LLM_PROVIDER=gemini`<br>`GEMINI_API_KEY=your_key` | Defaults to `gemini-2.5-flash` |
| **OpenAI** | `MEMORY_FABRIC_LLM_PROVIDER=openai`<br>`OPENAI_API_KEY=your_key`<br>`OPENAI_MODEL=gpt-4o-mini` *(opt)*<br>`OPENAI_API_BASE=...` *(opt)* | Can connect to custom local/remote OpenAI-compatible endpoints |
| **Anthropic** | `MEMORY_FABRIC_LLM_PROVIDER=anthropic`<br>`ANTHROPIC_API_KEY=your_key` | Defaults to `claude-3-5-haiku-20241022` |
| **Ollama** | `MEMORY_FABRIC_LLM_PROVIDER=ollama`<br>`OLLAMA_HOST=...` *(opt)*<br>`OLLAMA_MODEL=gemma2` *(opt)* | Offline, local reasoning |

> **Model quality matters for deep Dreaming.** Consolidation quality — especially
> contradiction detection — degrades with small local models, and the failure is
> silent (the model simply returns an empty `contradictions` list). In our testing an
> 8B-class model (qwen3-vl:8b) missed a deliberately planted TTL conflict; prefer a
> ~14B+ model (or a hosted provider) when you rely on `dream --mode deep` for
> semantic conflict detection. As a safety net, Memory Fabric always runs a
> deterministic heuristic that flags store files with overlapping wording but
> divergent numbers, independent of the LLM's answer.

---

## LLM Debugging

If you want to view the exact prompts sent and responses received by the LLM providers (Gemini, OpenAI, Anthropic, Ollama), you can enable LLM debug logging.

- **Via the CLI**: Pass the `--debug-llm` global flag **before** the subcommand:
  ```sh
  ai-memory --debug-llm dream --mode deep
  ```
  This automatically prints logs to `sys.stderr` and appends them to a file named `llm_debug.log` (in `.ai-memory/llm_debug.log` if the directory exists, otherwise in the current working directory).

- **Via Environment Variables**: Set the `MEMORY_FABRIC_LLM_DEBUG` variable in your environment:
  - `stderr`: Output prompts and raw JSON responses only to `sys.stderr`.
  - `1` or `true`: Output to `sys.stderr` and write to the default `llm_debug.log` file.
  - `/path/to/log.txt` (or any other custom value): Append logs to a custom file path.

To protect your credentials and API keys, headers like `Authorization` and `x-api-key` are automatically redacted as `[REDACTED]` in the debug logs.

---

## Write Safety

Every write path runs secret detection before saving. Detected secrets are replaced with `[REDACTED_SECRET]` and returned in the `redactions` field of the response. File locking prevents concurrent write corruption.

Eval scans existing memories for likely secrets but does not rewrite existing files. It reports what needs manual review.

---

## Requirements

- Python >= 3.11
- `mcp >= 1.0.0` (optional, required for MCP server only)
- `rg` (optional; ripgrep speeds up keyword search, Python fallback used when absent)

---

## Contributing

Contributions are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup, the
checks CI enforces, and the store-first conventions. For anything security-sensitive,
see [`SECURITY.md`](SECURITY.md) rather than opening a public issue.

## License

[MIT](LICENSE) — © 2026 Memory Fabric Contributors. No telemetry, no account, no cloud.
