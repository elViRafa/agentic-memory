# December improvement plan remediation

**Status as of 2026-12-04.** The editable checkout contains most of the planned implementation. Local `main` and its tracking branch point to `cc9c73e` (`v1.5.0`). Fix the redactor before repairing stored citations. Fix the SDK diagnostic before using Doctor warning counts to judge the rollout. Performance work can proceed alongside both fixes. [Original acceptance criteria](improvement-plan-2026-12.md) · [Implementation checkpoints](../IMPLEMENTATION_SUMMARY.md)

The audit found open work in P1.2, P2.2, P3.3, P3.4, P4.3 and P4.4. The other ten items passed their local checks. The baseline on Windows was 601 tests passed, one skipped and 149 subtests passed on each SDK, with 85.91% coverage on MCP 1.27.2 and 86.01% on 2.3.0. Seven Linux smoke tests passed. The audit did not exercise macOS.

## 1. Fix the two reproduced defects

| Item | Change | Verification |
|---|---|---|
| **P1.2 — Secret redaction** | Add failing tests for the audit’s two cases in `tests/test_security.py`. The previous release masked a valid synthetic 44-character Base64 value that the current directory-name heuristic accepts. A long extensionless Windows artifact path is also masked. Update path recognition to consider separators and surrounding text while preserving explicit credential detection. | Exercise the public redactor and a disposable store write. Assert that the entire synthetic credential is masked, that both Windows and POSIX versions of the artifact path survive byte-for-byte, and that the existing URL, assignment, JWT and prefixed-token cases pass. [Redactor](../src/memory_fabric/security.py) |
| **P4.4 — SDK detection** | Make Doctor use the server’s SDK detection. Its direct FastMCP import reports MCP as missing on 2.3.0 even though the server starts. Add a CLI regression for that combination. | Run `doctor --offline` with the core-only install, MCP 1.21.1, 1.27.2, 2.0.0 and 2.3.0. Check the actual warning and server availability in each environment. Reconcile the written support floor with the verified package constraint of `>=1.21.1,<3`. The checkpoint documents why earlier 1.x releases failed registration. [Doctor](../src/memory_fabric/storage/doctor.py) · [SDK detection](../src/memory_fabric/_mcp_sdk.py) |

## 2. Close the performance gaps

Use the same corpus revision, interpreter, machine and arguments before and after each change. Record the note count, index state, first run, individual warm samples and maximum. Use a temporary SQLite index and disable the Field Diary for measurements.

- **P2.2 — Sentence probe.** On `retrieval-pilot`, the warm eval path took 103–128 ms and the standalone path took 240–266 ms. Eval supplies parsed bodies. The standalone path walks the store and parses Markdown again. Time enumeration, parsing, candidate selection and search separately. If parsing dominates, reuse validated indexed data for unchanged files and retain the scan fallback. Test edits, deletions and legacy review exclusions on both paths. Close when both warm entry points return the expected note in under 200 ms on the 576-note fixture. Recheck the existing 500-note semantic benchmark against its separate 100 ms warm target with injected and real embeddings. [Probe](../src/memory_fabric/eval/_retrieval_probe.py)
- **P4.3 — Digest.** Six CLI runs produced identical bytes per workspace. One `retrieval-pilot` run reached 541 ms against a 500 ms target. Time fresh-process startup separately from `digest_memory` to locate the delay before changing code. Reuse existing metadata only if it preserves date filtering, ordering and newly edited entries. Repeat ten fresh-process runs per workspace on `retrieval-pilot` and `finance-workspace` with a fixed cutoff. Record every sample and require matching output bytes and elapsed times below 500 ms. [Digest](../src/memory_fabric/storage/digest.py)

## 3. Resolve handoff behavior before migrating existing notes

**P3.3.** The plan specifies closure by top-level category. The implementation uses a named lane or shared nested folder. Consequently, successive top-level `next-session-*` notes can both stay active. Conversely, closing every handoff in a category could retire independent work.

New top-level handoffs without an explicit lane enter their category’s `default` lane. Explicit lanes and nested folders still separate independent work. The live `retrieval-pilot` category contains different workstreams, including model export, training and evaluation. Existing unscoped notes therefore remain open for individual review during rollout. Tests cover top-level successors, independent lanes and folders, explicit supersession, retries and concurrent writes. [Handoff write path](../src/memory_fabric/storage/store.py)

## 4. Qualify the release and apply the fleet rollout

Run the full test suite and MCP contracts on both SDK majors, Ruff lint and format checks, mypy, and `sync-agents --check`. Verify at least 85% coverage, the 25,000-byte module limit, and hook execution on Windows, Linux and macOS. Build and smoke-test the wheel from the intended release commit. Record the version and commit used for the rollout so each workspace can verify its installed executable.

For **P3.4**, start with the package repository, then use `retrieval-pilot` as the first downstream installation. Before each apply, record the current package version, workspace diff, managed hook settings and memory snapshot. Inspect `upgrade-workspace --dry-run` for each repository. If a migration damages existing content or breaks hooks, restore the affected files and prior package or hook configuration before proceeding to the next workspace.

| Workspace | Work to complete |
|---|---|
| **agentic-memory** | Review old candidates with `clean --dry-run`, resolve the two broken evidence findings, review resolved high-priority notes and add 5–10 real retrieval cases. Refresh generated maps and confirm the next upgrade preview is empty. |
| **retrieval-pilot** | Upgrade the 1.4.6 environment to the qualified release. Repair Git and Cursor hooks, merge driver and agent rules. Recover redacted paths from source or Git history, then recheck the 61 broken-evidence findings. Triage reviews, handoffs and the 177 high-priority notes out of 547 flagged by eval. Add a retrieval fixture and rerun the no-save eval, which scored 94 and exited 1 in the audit. |
| **game-workspace** | Migrate the legacy decisions and debt maps, repair the obsolete Python hook path, install Cursor hooks and clean duplicate managed instructions. Resolve the two broken citations, review the seven advisory stale lines and add a retrieval fixture. |
| **finance-workspace** | Populate framework and terminology steering from project sources, including PIX rule precedence and reconciliation vocabulary. Sync the generated agent files, install hooks and add a retrieval fixture. Preserve the passing evidence check. |
| **android-relay** | Populate relay and capture terminology, sync the missing managed instructions into `AGENTS.md`, repair the `approved-pix-alerts` citation, refresh maps and install Git and Cursor hooks. |

## 5. Sign off against the original targets

Run `doctor --offline`, `verify --check`, `sync-agents --check`, `upgrade-workspace --dry-run` and `eval --no-save` with the qualified executable in each workspace. Record exit codes, outstanding findings, retrieval fixture results and the second upgrade preview. Run two consecutive light Dreams on a disposable copy of the repaired `retrieval-pilot` store and confirm the second adds zero duplicate review proposals.

Use comparable Doctor settings and the **original** warning counts for the P3.3 reduction target. A reduction greater than 75% permits at most **8** warnings on `retrieval-pilot` (35 originally, 30 at audit), **2** on `finance-workspace` (10 → 3) and **1** on `android-relay` (8 → 3). Track `game-workspace` separately (22 → 15). Keep genuine warnings visible and mark the target open wherever counts still exceed it.

Update the December checkpoint with the release commit, per-workspace results, SDK matrix, benchmark samples and any agreed change to the handoff or SDK contract. Close each item when its recorded evidence meets its acceptance criterion.

## December 5 build checkpoint

- **P1.2.** Fixed the two reproduced redaction regressions. Unit and store-write tests cover the slash-delimited synthetic credential and the extensionless Windows artifact path.
- **P2.2.** The standalone probe now reads note bodies from the refreshed SQLite index and reuses that connection for search. Schema 6 backfills a body offset for existing rows while retaining their embeddings. The scan remains available when SQLite is unavailable.
- **P3.3.** The category default applies to new top-level handoffs. A prose-only replacement enters review and cannot close the active handoff. Fleet warning reductions remain an open acceptance criterion.
- **P4.3.** Digest skips reading older dated journals and avoids importing evaluation and HTTP provider code during startup. Both workspaces produced the same output hashes as before the changes.
- **P4.4.** Doctor uses the server’s SDK detection. The working-tree wheel passed availability checks with no SDK and with MCP 1.21.1 and 2.0.0. Linux hook, digest and MCP smoke tests passed. The wheel still reports version 1.5.0 and is a build artifact.
- **Passive capture regression.** A pending per-commit capture could regenerate a shared episodic map and block a subsequent Git merge when enough time elapsed between captures. Passive capture now writes only its per-commit note and leaves the shared map refresh to Dreaming. The merge regression passes with the debounce disabled.

During the December 5 Windows build, latency exceeded the thresholds in an earlier series with concurrent work. Six warm standalone probes took **223–657 ms** and five warm eval probes took **187–345 ms**. Fresh-process digest samples took **496–1,589 ms** for `retrieval-pilot` and **571–1,299 ms** for `finance-workspace`. Injected and real embeddings on the 500-note fixture took **152–203 ms** and **150–179 ms** warm, respectively.

After the test suites stopped, the 551-note corpus passed every retrieval check. Six warm standalone probes took **143.6–154.6 ms** and five warm eval probes took **130.5–168.8 ms**. Ten fresh digest runs per workspace with cutoff `2026-11-28` took **346.8–374.5 ms** for `retrieval-pilot` and **311.9–350.1 ms** for `finance-workspace`, with stable output bytes. Injected embeddings took **76.0–94.2 ms** warm and embedded only the query after filling the cache. FastEmbed 0.9.1 with cached all-MiniLM-L6-v2 model files took **87.2, 102.0 and 106.4 ms** warm. The real-embedding 100 ms target remains open.

Upgrade previews completed successfully for all five workspaces. Agent-rule changes are still pending in all four downstream workspaces. Release qualification and the downstream rollout remain open.

| Final verification | Result |
|---|---|
| Windows, MCP 1.27.2 | 605 passed, 1 skipped, 152 subtests passed, 85.84% coverage |
| Windows, MCP 2.3.0 | 605 passed, 1 skipped, 152 subtests passed, 85.93% coverage |
| Linux hook, MCP, digest and capture smoke | 47 passed, 23 subtests passed |
| Ruff lint and format, mypy, agent-rule sync | Passed |
| Wheel smoke | Passed with the core-only install, MCP 1.21.1 and MCP 2.0.0 |

## December 5 continuation

### P2.2 — Warm semantic search passed

The index refresh now constructs and sorts paths only for new or changed files. Keyword search loads just the SQLite columns it ranks. Semantic scoring reuses the query norm and the norms computed while validating cached vectors. All 63 focused retrieval, recall and benchmark tests passed, with 8 passing subtests. They cover edits, deletions, embedding reuse and lexical fallback.

All runs used the same 500-note `benchmarks/coding-memory/search_latency.py` fixture, the first English query, CPython 3.13.14 and SQLite 3.50.4 on Windows. Each cold query started with an empty temporary schema 6 index. FastEmbed was unloaded at the start of its cold runs. Warm queries reused the populated index in the same process. The Field Diary was disabled. FastEmbed means version 0.9.1 on CPU with cached `sentence-transformers/all-MiniLM-L6-v2` files. The injected model was `custom:shake128-384`. The verified cache runs contained 500 vectors of dimension 384 and embedded exactly one query per warm sample.

| Build and run | Model | Cold (ms) | Warm samples in order (ms) | Warm max (ms) |
|---|---|---:|---|---:|
| Baseline, standard | FastEmbed | 25,934.107 | 79.420, 97.624, 100.700 | 100.700 |
| Baseline, profile session | FastEmbed | 19,999.08 | 96.33, 103.39, 100.84, 100.75, 108.85, 104.04, 97.34, 99.29 | 108.85 |
| Baseline, instrumented same index | FastEmbed | — | 101.35, 103.73, 94.31, 107.46, 104.84, 103.76 | 107.46 |
| Refresh only, standard 1 | FastEmbed | 19,427.360 | 65.178, 77.481, 82.094 | 82.094 |
| Refresh only, standard 2 | FastEmbed | 18,289.910 | 77.836, 89.562, 70.358 | 89.562 |
| Refresh only, standard 3 | FastEmbed | 19,619.227 | 65.207, 80.274, 83.371 | 83.371 |
| Refresh only, cache check 1 | Injected | 844.62 | 91.60, 77.08, 83.75, 88.18, 97.45 | 97.45 |
| Refresh only, cache check 2 | Injected | 1,020.75 | 115.03, 111.29, 111.09, 108.05, 113.60 | 115.03 |
| Refresh only, cache check | FastEmbed | 23,551.05 | 115.55, 106.12, 111.88, 105.82, 111.70 | 115.55 |
| Refresh and column projection | Injected | 658.60 | 84.45, 70.01, 67.73, 75.33, 87.46 | 87.46 |
| Refresh and column projection, 1 | FastEmbed | 21,815.27 | 66.34, 83.89, 83.91, 88.21, 79.41 | 88.21 |
| Refresh and column projection, 2 | FastEmbed | 19,986.85 | 61.16, 100.20, 94.45, 90.31, 77.80 | 100.20 |
| Final, cache check | Injected | 535.10 | 41.33, 49.70, 49.71, 51.25, 45.09 | **51.25** |
| Final, cache check 1 | FastEmbed | 19,870.70 | 51.99, 55.96, 62.56, 58.73, 50.59 | 62.56 |
| Final, cache check 2 | FastEmbed | 21,182.21 | 58.71, 63.39, 75.70, 68.79, 74.08 | **75.70** |
| Final, cache check 3 | FastEmbed | 24,547.97 | 59.60, 75.48, 74.25, 74.83, 75.54 | 75.54 |

The baseline profile put index refresh at 26.71–37.40 ms and full row loading at 12.13–17.67 ms per query. The first injected cache check measured successfully but left its inspection connection open during temporary-directory cleanup. Subsequent runs closed that connection before cleanup.

#### Live sentence probe regression check

Both probe entry points found `architecture/ask-spurgeon-rag` on the current 551-note `retrieval-pilot` corpus. Each series used a fresh temporary SQLite index, with embeddings and the Field Diary disabled. Eval received 551 pre-parsed bodies. The workspace Git status matched before and after the measurements. Earlier reruns on the final code had standalone outliers of 206.44 and 252.86 ms. All samples in the last two consecutive runs were under 200 ms.

| Entry point and run | Cold (ms) | Warm samples in order (ms) | Warm max (ms) |
|---|---:|---|---:|
| Standalone 1 | 683.22 | 130.61, 129.78, 133.26, 137.19, 135.61, 132.00 | **137.19** |
| Eval 1 | 538.92 | 108.08, 112.04, 107.11, 103.26, 107.28 | 112.04 |
| Standalone 2 | 670.45 | 117.76, 123.63, 114.38, 109.92, 111.89, 108.08 | 123.63 |
| Eval 2 | 506.76 | 112.58, 98.32, 98.79, 95.91, 103.12 | **112.58** |

### P4.4 — Release qualification open

Local and remote `main` point to `cc9c73e` (`v1.5.0`), and GitHub lists `v1.5.0` as the latest release. The remediation is in the working tree. GitHub CI passed its macOS Python 3.11–3.14 jobs for `cc9c73e`. The 3.14 job ran the real-commit capture hook test successfully. The remediation still needs macOS hook execution and wheel smoke tests from its own release commit. [Published baseline macOS job](https://github.com/elViRafa/agentic-memory/actions/runs/46147756114/job/140987435714)

The intended version, release commit and publication authorization are pending. The Release workflow dispatch creates and pushes a tag before the candidate jobs run. The existing CI workflow can exercise macOS on a candidate pull request.

| Working-tree verification | Result |
|---|---|
| Windows, MCP 1.27.2 | 605 passed, 1 skipped, 152 subtests passed, 85.84% coverage |
| Windows, MCP 2.3.0 | 605 passed, 1 skipped, 152 subtests passed, 85.93% coverage |
| Linux retrieval, hooks and MCP smoke | 72 passed, 2 subtests passed |
| Ruff lint and format, mypy, agent-rule sync | Passed |
| Python module size | Largest was `storage/_doctor_memory.py` at 24,854 bytes |

The initial Windows coverage attempt inherited numbered Git configuration overrides. Git subprocesses failed with a missing `GIT_CONFIG_VALUE_0`. Both suites passed after removing those overrides in the test process and using a temporary Git config.

### P3.4 — Workspace rollout open

The rollout awaits the qualified release. `agentic-memory` is first, followed by the `retrieval-pilot` pilot. Evidence repair, review and legacy handoff triage, retrieval fixtures, and repeat upgrade previews remain pending.

### P3.3 — Fleet acceptance open

The post-rollout Doctor recount and the two applied light Dreams require the repaired stores. The original baselines and warning limits in section 5 remain the acceptance criteria. Legacy unscoped handoffs need review by workstream as part of the rollout.

## December 5 release preflight

### Git status

Local `main`, the tracking branch, remote `main` and the `v1.5.0` tag all resolve to `cc9c73e7c425cb307203588c108e779419421c94`. GitHub and PyPI still list `1.5.0` as current. The main checkout started with an empty staging area, 114 modified files, one deleted file and 81 untracked files, including the three December documents. The preflight ran in a detached temporary worktree. [Latest GitHub release](https://github.com/elViRafa/agentic-memory/releases/tag/v1.5.0)

### Installed versions

| Environment | Python | Memory Fabric | MCP SDK |
|---|---|---|---|
| `agentic-memory/.venv` | 3.14.0 | 1.5.0 editable | 1.27.2 |
| `retrieval-pilot/.venv` | 3.13.14 | 1.4.6 | 1.30.0 |
| Default `ai-memory` on PATH (`uv tool`) | 3.14.0 | 1.5.0 | 1.30.0 |

A second PATH executable reports `1.4.6`. `game-workspace`, `finance-workspace` and `android-relay` have no `.venv/Scripts/python.exe` at their roots.

### P4.4 — Windows wheel preflight passed

Built the sdist and `memory_fabric-1.7.0-py3-none-any.whl` with CPython 3.14.0. The temporary checkout used the pending source, tests, benchmark and package changes plus a provisional version bump in the package, README, ROADMAP and server manifest. The wheel SHA-256 is `0ea639c2904926b0361be7e6fd13bb87fe6c5a40f42d647ea95ebd076702967b`.

| Fresh Windows install | Smoke result |
|---|---|
| Core only | CLI reports 1.7.0. Offline Doctor and the server entry point report the missing optional SDK. |
| MCP 1.21.1 | CLI, Doctor, MCP contracts and real stdio/SSE passed. 21 tests passed. |
| MCP 1.27.2 | CLI, Doctor, MCP contracts, real stdio/SSE, hook execution and version checks passed. 33 tests passed. |
| MCP 2.0.0 | CLI, Doctor, MCP contracts and real stdio/SSE passed. 21 tests passed. |
| MCP 2.3.0 | CLI, Doctor, MCP contracts, real stdio/SSE, hook execution and version checks passed. 33 tests passed. |

Ruff lint and format and mypy passed. The largest Python module was 24,854 bytes. The regular CI evidence check (`verify --no-mark`) initially exited 1 because `architecture/decisions/cursor-hooks-now-viable` cited the removed `src/memory_fabric/cli.py` path. In the temporary worktree, the note now cites `client_hooks.py`, `_cursor_hooks.py` and `cli/_workspace.py`. The same check then exited 0 with all 11 evidence-bearing files passing. After regenerating seven managed instruction files in the temporary worktree, `sync-agents --check` exited 0.

**P4.4 remains open.** `v1.7.0` is proposed. The release version, commit or authorization to prepare it, and permission to push for CI and publish after qualification await confirmation. macOS hooks and the wheel smoke must pass on the approved release commit. The prior macOS jobs qualified `cc9c73e`. [Baseline macOS CI job](https://github.com/elViRafa/agentic-memory/actions/runs/46147756114/job/140987435714)

### P3.4 — Workspace rollout open

The rollout starts with `agentic-memory` after publication, followed by the `retrieval-pilot` pilot.

### P3.3 — Fleet acceptance open

The comparable Doctor recount and two consecutive light Dreams on a disposable copy of the repaired `retrieval-pilot` store follow the workspace repairs.

## December 5 release execution

### P4.4 — Release qualification

Version 1.7.0 was approved and prepared in a separate Git worktree. [PR #2](https://github.com/elViRafa/agentic-memory/pull/2) qualified candidate `977f4a4d44327902d590b0d8f1b056d1f0f466af` and merged as `c13a3d1519fb698e780ef8d473e9b8968196abd6` with an identical file tree. The existing working changes and the three untracked December documents stayed in the original checkout.

#### CI and macOS hooks

| Run | Result |
|---|---|
| [Candidate PR CI](https://github.com/elViRafa/agentic-memory/actions/runs/47521156955) | All 14 jobs passed. |
| [Merged-commit CI](https://github.com/elViRafa/agentic-memory/actions/runs/47521604608) | All 14 jobs passed, including Windows, Linux, and macOS on Python 3.11–3.14, Ruff, mypy, and evidence verification. |
| macOS hook execution | The real Git post-commit capture and POSIX Cursor hook tests passed on Python 3.11–3.14 in both runs. |

The Cursor decision now cites `client_hooks.py`, `_cursor_hooks.py` and `cli/_workspace.py`. The merged-commit wheel verified all 11 evidence-bearing files and passed `sync-agents --check`. The largest source module was 24,854 bytes.

#### Wheel smoke

A fresh sdist and wheel were built from the clean checkout of the merge commit on Windows with CPython 3.14.0. The locally verified wheel SHA-256 is `4a9d5b51d6d908205d956a7b49b859dbd909f475dd9449d1e23ec0486113a53f`. Each test environment installed that wheel and confirmed the import came from the virtual environment.

| Install | Result |
|---|---|
| Core only | Version 1.7.0, workspace init, offline Doctor, and missing optional SDK diagnostic passed. |
| MCP 1.21.1 | 21 checks passed, including real stdio and SSE. |
| MCP 1.27.2 | 33 checks passed, including contracts, transports, hooks, and version checks. |
| MCP 2.0.0 | 21 checks passed, including real stdio and SSE. |
| MCP 2.3.0 | 33 checks passed, including contracts, transports, hooks, and version checks. |

The identical candidate tree also passed both full installed-wheel Windows suites. Each had 605 tests passed, one skipped, and 152 passing subtests. Coverage was 85.84% on MCP 1.27.2 and 85.93% on MCP 2.3.0.

#### Publication

The annotated tag `v1.7.0` was pushed after the merged-commit checks passed. The remote tag peels to `c13a3d1519fb698e780ef8d473e9b8968196abd6`. The tag triggered the [existing Release workflow](https://github.com/elViRafa/agentic-memory/actions/runs/47549374212).


The Release workflow completed successfully with all 18 jobs passing. It published the wheel and sdist to [PyPI](https://pypi.org/project/memory-fabric/1.7.0/), created the [GitHub release](https://github.com/elViRafa/agentic-memory/releases/tag/v1.7.0) with both distributions and the MCPB bundle, and published the registry entry. The PyPI wheel SHA-256 is `f9acf33e63e80402f7ad4ba50cdcb30885845dfc9bacc7f00f3d53b1d383bb69`. The rollout used the published wheel after verifying that hash against PyPI metadata. **P4.4 is closed.**


### P3.4 — Workspace rollout

The rollout used the published 1.7.0 wheel. The package repository used a dedicated runtime under `%LOCALAPPDATA%/memory-fabric/releases/1.7.0`, preserving the editable development environment. The downstream pilot upgraded its existing Python 3.13.14 environment from Memory Fabric 1.4.6 to 1.7.0 and retained MCP 1.30.0. Pre-apply reports recorded Git status, hook and client configuration hashes, installed versions, and upgrade previews. The memory snapshots were `memory-20261205T1448020300` for `agentic-memory` and `memory-20261205T1450060300` for `retrieval-pilot`.

| Acceptance check | agentic-memory | retrieval-pilot |
|---|---|---|
| Managed configuration and views | Refreshed Cursor hooks and generated views. Agent-rule sync passed. | Repaired Git and Cursor hooks, registered the merge driver, rewired Cursor and Claude Code to the workspace server, removed the obsolete duplicate Memory Fabric block, and refreshed views. The project-specific Modal instructions were preserved. Agent-rule sync passed. |
| Second `upgrade-workspace --dry-run` | Exit 0, no actions | Exit 0, no actions |
| `verify --check` | Exit 0, zero broken or stale-line findings in 31 files. Both broken CLI citations were repaired. | Exit 1, 45 broken findings across 255 checked files, down from 61 across 254. No stale lines and 12 skipped references. Restored citations only where a source or Git revision supported the repair. |
| `eval --no-save` | Score 94, exit 1. Remaining failures include priority inflation and the missing default retrieval fixture. | Score 95, exit 1, up from 94. Remaining failures include broken evidence, priority inflation, and the missing default retrieval fixture. |
| Five-case retrieval suite via `bench --suite` | All five passed keyword search at rank 1–4 and task context. | All five final cases passed keyword search at rank 1 and task context. The earlier broad refusal-slice case missed its older target and was recorded separately. |

The local `clean --dry-run` found no excess candidates under the current retention settings. Five local entries were lowered in priority. In the pilot, high priority dropped from 178 of 551 notes to 159 of 552. There were 33 pending items before applying the upgrade, 54 after the initial review migration and Dream, and 19 after the final refresh. Review triage archived 41 false proposals and applied three source-supported supersessions in the CPT continuation, OT author-open training, and OT corpus-chat evaluation workstreams. The pilot left other handoffs in place where their successor was unclear.

Both benchmark suites were saved outside the live stores as `agentic-retrieval.yaml` and `pilot-retrieval.yaml` under `<temp-dir>/mf-release-1.7.0-61243684/rollout`. The default eval fixture paths remain open because the repository requires Memory Fabric MCP writes and the available MCP tools provide no writer for `evals/retrieval.yaml`. Other outstanding pilot work includes the 45 evidence findings, further priority review, and unresolved reviews and handoffs. The remaining downstream workspaces were checked read-only for the Doctor recount. **P3.4 remains open.**

The two original December plan and audit files still match their starting hashes. The original remediation-plan bytes precede these appended checkpoints. All three documents remain untracked in the original checkout.

### P3.3 — Doctor warning recount

The published 1.7.0 runtime ran `doctor --offline` in every workspace with the Field Diary disabled. All commands exited 0, with no errors. None reported the targeted accent-slug, generated store-index, or dated-journal false positives.

| Workspace | Original warnings | Recount | Reduction | Target |
|---|---:|---:|---:|---|
| retrieval-pilot | 35 | 25 | 28.6% | Open, limit 8 |
| finance-workspace | 10 | 5 | 50.0% | Open, limit 2 |
| android-relay | 8 | 3 | 62.5% | Open, limit 1 |
| game-workspace | 22 | 15 | 31.8% | Tracked separately |

The same agentic-memory command reported 20 warnings after the local rollout. **The P3.3 warning-reduction criterion remains open.**

### P3.3 — Duplicate-review check

A disposable copy used the repaired `retrieval-pilot` snapshot `memory-20261205T1459050300` and its review queue, including settled records. Both light Dreams were applied with cooldown disabled. They created snapshots `memory-20261205T1459080300` and `memory-20261205T1459200300`. Each run started and ended with 62 queue records and added zero reviews and zero duplicate review keys. The live queue and Git status matched before and after. **The duplicate-review criterion passed.**



## December 5 acceptance continuation (candidate da4e638)

The candidate landed locally on `codex/december-acceptance` at da4e6384c9cf78cd5c3d63984733c78958cf2749 in the isolated worktree.
Fleet verification used published v1.7.0 from c13a3d1. The pilot used its own Python 3.13.14 and MCP 1.30.0 installation.
The package and other three workspaces used the dedicated Python 3.14.0 and MCP 1.27.2 release runtime.
Performance tests used separate temporary SQLite indexes and disabled the Field Diary. The evidence directory contains raw JSON, command lines, environment versions, profile traces, and repair ledgers.
Local evidence bundle

### P2.2 — Semantic timing and sentence probes

All four candidate groups passed. The 500-note fixture, query, embeddings cache shape, and call sequences matched across each baseline and candidate pair.
The earlier v1.7.0 investigation reproduced five Python 3.14 misses in 20 warm calls, peaking at 117.02 ms. The corresponding Python 3.13 run peaked at 80.87 ms.
Cached vector load and norm calculation accounted for 15.56–37.72 ms in that profile. Query embedding took 5.08–9.27 ms.

| Build | Python | Embedder | Cold (ms) | 20 warm samples (ms) | Max (ms) |
|---|---|---|---:|---|---:|
| v1.7.0 | 3.13.14 | injected | 601.934 | 45.695, 57.007, 51.113, 47.264, 46.152, 49.979, 48.068, 46.860, 52.377, 50.982, 46.937, 47.011, 43.112, 54.224, 51.595, 40.443, 43.237, 36.446, 54.212, 72.376 | 72.376 |
| da4e638 | 3.13.14 | injected | 438.500 | 43.856, 42.781, 30.651, 29.047, 30.300, 32.845, 40.384, 34.096, 34.258, 34.438, 29.263, 29.996, 35.705, 32.914, 29.587, 31.575, 31.817, 41.974, 42.056, 33.728 | 43.856 |
| v1.7.0 | 3.13.14 | real | 18210.368 | 44.299, 55.229, 58.515, 55.915, 57.501, 54.783, 55.578, 60.694, 59.821, 57.586, 58.167, 58.788, 52.783, 51.811, 56.266, 57.969, 62.146, 55.319, 50.839, 45.586 | 62.146 |
| da4e638 | 3.13.14 | real | 17408.855 | 40.120, 51.866, 39.288, 50.742, 46.555, 47.664, 47.547, 47.751, 38.100, 41.562, 44.745, 50.419, 43.197, 40.336, 48.566, 49.631, 47.755, 47.149, 42.293, 48.939 | 51.866 |
| v1.7.0 | 3.14.0 | injected | 428.516 | 36.607, 36.943, 36.852, 36.041, 34.510, 34.537, 37.541, 33.684, 34.477, 33.275, 34.005, 34.550, 34.600, 34.328, 34.588, 34.108, 34.453, 35.275, 38.919, 35.883 | 38.919 |
| da4e638 | 3.14.0 | injected | 417.198 | 38.591, 39.382, 29.386, 31.694, 31.216, 27.419, 30.325, 30.867, 31.243, 28.670, 28.818, 29.307, 29.581, 28.020, 30.553, 34.291, 30.437, 30.885, 29.022, 31.056 | 39.382 |
| v1.7.0 | 3.14.0 | real | 18534.106 | 47.038, 56.539, 56.885, 54.527, 54.811, 49.761, 58.535, 51.694, 50.361, 44.023, 51.148, 54.245, 62.680, 56.119, 53.444, 51.880, 53.572, 54.350, 59.238, 46.800 | 62.680 |
| da4e638 | 3.14.0 | real | 19318.834 | 43.964, 38.001, 37.716, 46.843, 35.904, 35.457, 46.629, 43.679, 48.876, 46.430, 47.854, 45.720, 48.783, 42.082, 41.516, 46.965, 42.060, 35.941, 48.121, 41.658 | 48.876 |

The real runs used FastEmbed 0.9.1 with cached all-MiniLM-L6-v2 on CPU. Both variants retained 500 vectors of dimension 384 and embedded exactly one query per warm call. Injected ranks, snippets, and scores matched exactly. Independent real-model runs had identical ranks, lines, and snippets with a maximum score difference of one unit in the sixth decimal place.

| Corpus | Probe | Cold (ms) | Warm samples (ms) | Max (ms) |
|---|---|---:|---|---:|
| Live pilot (553 bodies) | standalone | 487.099 | 98.249, 102.333, 91.159, 90.255, 91.698, 98.574 | 102.333 |
| Live pilot (553 bodies) | preparsed | 379.867 | 83.761, 84.046, 83.246, 89.682, 108.199 | 108.199 |
| Nearest snapshot (546 eligible bodies) | standalone | 404.226 | 94.386, 92.361, 93.646, 91.343, 88.014, 94.296 | 94.386 |
| Nearest snapshot (546 eligible bodies) | preparsed | 403.747 | 83.053, 87.133, 83.897, 87.301, 86.763 | 87.301 |

Both paths found `architecture/ask-spurgeon-rag`. The historical check remains open for the exact 576-note corpus. Snapshot memory-20261204T1050520300 contains 578 notes, 32 of which are legacy reviews excluded from both paths. No retained snapshot or sampled recent Git revision matched the exact original corpus.

### P4.3 — Digest CLI

The final candidate passed both ten-run series with cutoff 2026-11-28. Both digests matched published v1.7.0 byte for byte on each fixed corpus.
An earlier intermediate candidate series included an 842.668 ms launch on retrieval-pilot. The completed refactor moved Markdown rendering and CLI argument setup off unrelated storage, viewer, client-hook and diary imports.

| Stage | Workspace | Candidate fresh-process samples (ms) | Max (ms) | Output SHA-256 |
|---|---|---|---:|---|
| Unchanged corpus | retrieval-pilot | 177.688, 184.824, 180.087, 179.200, 185.143, 178.470, 174.327, 173.309, 178.597, 172.138 | 185.143 | 94a0076f2ecab9dc231c3a15e2d3e8876a5e273286be1c819f4043a840dbad95 |
| Unchanged corpus | finance-workspace | 163.649, 164.297, 170.976, 181.990, 172.727, 187.700, 184.267, 173.799, 225.840, 168.886 | 225.840 | 8017c44857c893c154f64145929fa5ebe528e846b0712ccf5b7fb5a4377c52e7 |
| Final repaired corpus | retrieval-pilot | 205.469, 159.939, 157.334, 159.290, 160.069, 161.818, 163.434, 157.628, 164.492, 161.205 | 205.469 | 6a6751f1eef068a6734b192609f9ef01517f080c0aee74cf261265aaa77c0a59 |
| Final repaired corpus | finance-workspace | 154.532, 153.133, 147.805, 147.831, 148.988, 153.120, 161.713, 161.067, 162.809, 165.130 | 165.130 | a738be0c1162075abd58429d2ab0c5c46875af86c524c3cc6cc964d7ec8990cf |

The JSON records retain both executable paths, all baseline samples, interpreter startup, CLI version startup, import traces, and renderer-only timing.
Before-rollout comparison (local evidence) · Final comparison (local evidence)

### P3.4 — Workspace rollout and eval

The four fixtures were installed through the new MCP writer and a second write left bytes unchanged. All twenty default cases passed no-save evaluation on v1.7.0.
game-workspace migrated its legacy decisions and debt, removed duplicate rules, repaired the hook runtime and merge driver, installed Cursor hooks, and verified two broken and seven advisory stale findings.
finance-workspace installed both hooks, authored PIX and reconciliation steering, and committed the three planned generated rule files in bae8d2e. Android-relay installed both hooks, synced AGENTS.md, refreshed maps, and verified the renamed Mercado Pago rule citation.

| Workspace | Evidence checked | Broken / advisory stale | Default cases | No-save eval score / exit | Sync | Two final upgrade previews |
|---|---:|---|---|---|---|---|
| agentic-memory | 32 | 0 / 0 | 5/5 | 99 / 1 | Pass | Empty / empty |
| retrieval-pilot | 255 | 31 / 0 | 5/5 | 99 / 1 | Pass | Empty / empty |
| game-workspace | 54 | 0 / 0 | 5/5 | 100 / 1 | Pass | Empty / empty |
| finance-workspace | 36 | 0 / 0 | 5/5 | 100 / 0 | Pass | Empty / empty |
| android-relay | 11 | 0 / 0 | No fixture in checklist | 100 / 0 | Pass | Empty / empty |

The pilot settled all 19 pending items and closed six corroborated historical handoffs. Its broken-evidence count fell from 45 to 31. The remaining set includes unretained job logs, checkpoints and model exports, redacted references without exact provenance, and a missing external field note. The final verify report lists each exact finding. The Colab OT1 handoff remains active pending source-backed closure.
Package and game-workspace evals exited 1 on priority inflation. The pilot exited 1 on broken evidence and priority inflation.
Citation provenance (local evidence) · Pilot evidence report (local evidence) · Review decisions (local evidence) · Handoff decisions (local evidence)

### P3.3 — Offline Doctor and duplicate reviews

| Workspace | Original warnings | Final warnings | Limit | Status |
|---|---:|---:|---:|---|
| retrieval-pilot | 35 | 14 | 8 | Open |
| finance-workspace | 10 | 1 | 2 | Pass |
| android-relay | 8 | 1 | 1 | Pass |
| game-workspace | 22 | 8 | — | Tracked separately |
| agentic-memory | — | 20 | — | Tracked separately |

The pilot's outstanding warnings are the actual PATH mismatch, high-priority inflation, a weak summary on a legacy uppercase slug rejected by the writer, numeric conflict heuristics, advisory prose supersession and ADR placement. Existing warning logic and genuine findings remain visible.
Two light Dreams on a disposable copy of memory-20261205T1615010300 started and ended with 62 records and created zero reviews and zero duplicate keys. The live queue and Git status matched before and after.
Offline pilot Doctor (local evidence) · Duplicate review check (local evidence)

### Candidate verification

Both full Windows suites passed 607 tests, one skip, and 153 passing subtests. Coverage was 86.14% on MCP 1.27.2 and 86.22% on MCP 2.3.0. Core-only CLI smoke, Ruff lint and format, mypy, the fixture-writer contracts, and the 25,000-byte module limit passed. The largest module was 24,854 bytes.
MCP 1 results (local evidence) · MCP 2 results (local evidence)

## December 5 acceptance status

### Release and candidate

The published fleet runtime is v1.7.0 at `c13a3d1`. The default uv CLI was upgraded from v1.5.0 to that release. The package's primary editable checkout still uses the original v1.5.0 baseline and contains ongoing working changes. The follow-up candidate `a26951e` is in the isolated worktree. [Draft PR #3](https://github.com/elViRafa/agentic-memory/pull/3)

At `280eeec`, both Windows suites passed **611 tests** and **153 subtests** with one skip. Coverage was **86.17%** on MCP 1.27.2 and **86.26%** on MCP 2.3.0. Ruff lint, Ruff format, mypy, and the 25,000-byte module limit passed. A wheel built from that commit installed into a fresh Windows environment and passed CLI and digest smoke checks. CI found that a same-size launcher replacement could reuse an outdated comparison result on Windows. Commit `238f114` reads fresh bytes, and 40 focused Windows tests passed on each SDK, including the replacement with an unchanged timestamp. MCP 1 full results (local evidence) · MCP 2 full results (local evidence)

The next Windows CI run exposed elapsed-time drift in an exact score assertion. Commit `a26951e` holds the recency weight constant in the semantic cache tests and leaves production ranking intact. All **14 CI jobs passed** for that commit. The final Windows suites each passed **611 tests**, one skip, and **153 subtests**, with 86.17% and 86.26% coverage on MCP 1.27.2 and 2.3.0. [Candidate CI](https://github.com/elViRafa/agentic-memory/actions/runs/47580663055) · MCP 1 rerun (local evidence) · MCP 2 rerun (local evidence)

### P2.2 and P4.3 — Performance

Commit `280eeec` took at most **39.967 ms** with injected embeddings and **61.526 ms** with FastEmbed on Python 3.13.14. Commit `238f114` took at most **40.054 ms** and **60.506 ms** respectively on Python 3.14.0. Both used the same 500-note fixture and 20 warm samples per embedder. Warm runs embedded only the query and reused all 500 cached vectors. Python 3.13 timings (local evidence) · Python 3.14 timings (local evidence)

The final 576-note scale check used 553 eligible notes from snapshot `memory-20261205T1615010300` and 23 synthetic calibration notes. Both paths found `architecture/ask-spurgeon-rag` on all samples. The standalone maximum was **116.436 ms** and the pre-parsed eval maximum was **110.076 ms**, below the 200 ms target in ten warm runs per path. The December 4 inline eval timing remains documented in the implementation checkpoint. The exact December 4 corpus is required to replay the original standalone workload. 576-note run (local evidence) · [Implementation checkpoint](../IMPLEMENTATION_SUMMARY.md)

Ten fresh digest launches per workspace produced byte-for-byte parity with v1.7.0 at cutoff `2026-11-28`. The candidate peaked at **262.478 ms** on `retrieval-pilot` and **291.300 ms** on `finance-workspace`. The published runtime reached **572.876 ms** and **525.591 ms** in the same comparison. The optimizations await release. Digest recheck (local evidence)

### P3.3 and P3.4 — Fleet sign-off

All five rule-sync checks passed and both final rollout previews were empty for each workspace. Six completed or reference notes in each of `agentic-memory` and `game-workspace` dropped to medium priority. Existing note bodies and the supersession link were verified after the writes. Both evaluations now pass.

| Workspace | No-save eval score / exit | Broken evidence | Offline Doctor warnings |
|---|---:|---:|---:|
| agentic-memory | 99 / 0 | 0 | 19 |
| retrieval-pilot | 99 / 1 | 27 | 14 |
| game-workspace | 100 / 0 | 0 | 8 |
| finance-workspace | 100 / 0 | 0 | 2 |
| android-relay | 100 / 0 | 0 | 1 |

The completed Colab OT1 record now closes the November 28 handoff. The pending-review count is zero. Two redacted placeholders were replaced with the tracked corpus catalog, which corroborates the frozen shelf and checksum. The original JSON output is unavailable and the notes record that gap. The S8 model export citation now points to the tracked runbook and an authenticated Hub revision that contained the model configuration and both shards. The tracked S8 resume runbook corroborates the plateau verdict and reports the step-800 result. Historical notes with repaired evidence have explicit archive dates.

`retrieval-pilot` still has **27 notes with broken evidence** across **27 unique missing references**, down from 61 notes before the release. The published eval also reports 136 of 553 notes at high priority. Older job logs, checkpoint files, and a field note remain unavailable. Both reachable Git history and the local reflog were checked. The matching-filename log found locally belonged to a different record. The exact missing paths are in the verify report. Pilot verify (local evidence) · Pilot eval (local evidence)

The original Doctor limits pass for `finance-workspace` and `android-relay`. The pilot improved from 35 to 14 warnings, a 60% reduction. Its limit is eight. The candidate fixes numeric parsing of version strings and model identifiers and recognizes identical PATH launchers. Real differences between installations and comparisons that still require review remain visible. Pilot Doctor (local evidence)

Two candidate light Dreams on a disposable copy of the repaired snapshot created zero duplicate review records. They surfaced 20 and one distinct proposals under the updated numeric detector. The pilot's live queue remained unchanged. Candidate review check (local evidence)

## December 5 follow-up closure

References marked as local evidence identify reports retained with the local acceptance records. Downstream workspace labels match the audit aliases.

### Release qualification

The isolated checkout qualified `ed0b162` for v1.7.1. PR #3 merged at `1d8385c` with the same Git tree. The primary checkout stayed on its editable v1.5.0 baseline with its development changes. The two December plans were updated in the isolated checkout. [PR #3](https://github.com/elViRafa/agentic-memory/pull/3) · [Candidate CI, 14 of 14 jobs](https://github.com/elViRafa/agentic-memory/actions/runs/47584131042)

`pytest tests/ --cov=memory_fabric --cov-fail-under=85 -q` passed on fresh Windows installs of the candidate wheel. The first local attempt inherited numbered Git overrides that broke Git subprocesses. Isolating those overrides and testing the installed launcher resolved the test-environment failure.

| SDK | Passed | Skipped | Passing subtests | Coverage |
|---|---:|---:|---:|---:|
| MCP 1.27.2 (local evidence) | 613 | 1 | 153 | 86.25% |
| MCP 2.3.0 (local evidence) | 613 | 1 | 153 | 86.33% |

Ruff lint, Ruff format, mypy, and the 25,000-byte source module limit also passed. Candidate CI covered Linux, macOS, and Windows on Python 3.11–3.14.

### P3.3 — Doctor and duplicate reviews

Doctor now recognizes explicit decision records when reporting misplaced ADRs. Imperative instructions inside historical run receipts no longer trigger the placement advisory. Seven actual records moved under `decisions/` with their effective dates, evidence, and original paths preserved. The legacy weighted S8 checklist received a source-specific summary, and scoped updates retained their original meaning. The completed refusal bot closes its earlier planning note. ADR moves (local evidence) · Note repair ledger (local evidence)

Two consecutive `dream --mode light --apply` runs on a disposable copy of `memory-20261205T2055300300` added 20 and one distinct review proposals and zero duplicate records in either run. The live review queue was unchanged by the disposable check. Duplicate-review run (local evidence) · Reproduction script (local evidence)

### P3.4 — Evidence and priority review

All 27 notes with broken evidence were repaired. The September and November pilot archives retain the matching S6, S7, S8, Gate 0, and long-refusal artifacts. The Pastor's Pocket source resolves to its exact `FIELD_NOTES.md` revision. Archive and note ledger (local evidence) · [Pinned field notes](https://github.com/TheTom/pastors-pocket-spurgeon/blob/55b3f58c66babfdbc96a2929957fd3b900ef98cc/FIELD_NOTES.md)

Version-specific Kaggle queries recovered the B v3 server log and checkpoint-250 trainer state and the B v6 checkpoint-75 trainer state. The B v3 trainer state has the 2.31624 to 2.46313 mix loss series. B v6 restored step 25 and recorded the Spurgeon losses at steps 25, 50, and 75. The invocations and SHA-256 values record the exact versions and artifact provenance. Kaggle retrieval (local evidence) · Kaggle citation and checksum ledger (local evidence)

The remaining unavailable original is the pilot's S7 replay checkpoint-600 `trainer_state.json`. The same run's retained training log and the pilot's S8 sweep runbook verify the replay checkpoint and Puritan loss. The note retains the original missing path and cites the corroborating sources. The original B v3 `b_output/b_logs.txt` path is also preserved in the note alongside the recovered versioned server log.

The review covered all 136 original high-priority notes. Twenty standing contracts, active regressions, or current results retained high priority. The other 116 moved to medium or low based on their documented status. Metadata-only appends now preserve stale review markers. `ai-memory verify --apply` cleared 25 legacy evidence markers, and the read-only check covered 262 notes with zero broken or stale citations before rollout. Priority decisions (local evidence) · Verification and marker repair (local evidence)

### Published release and rollout

The GitHub **Release** workflow passed all 18 jobs for v1.7.1 and published the wheel and sdist to PyPI, the MCP registry entry, and the GitHub release with MCPB. The published wheel SHA-256 was `926c470df160fd5a2ceea61b6a4267db8573f63b53d8071479c38125b8a7b0c7`. The rollout matched that digest against PyPI and GitHub before installation. It upgraded the default uv CLI and the pilot's existing virtual environment. The package and three other workspaces used the dedicated 1.7.1 runtime. A running Windows MCP launcher held a file lock during the in-place uv reinstall. Targeted recovery restored the console launcher and MCP dependencies, kept the running process alive, and verified the installed package and uv pin. The three existing Cursor MCP entries pinned to 1.7.0 were repointed with the project-scoped client installer. [Merged-commit CI](https://github.com/elViRafa/agentic-memory/actions/runs/47585116390) · [Release CI](https://github.com/elViRafa/agentic-memory/actions/runs/47585419536) · [GitHub release](https://github.com/elViRafa/agentic-memory/releases/tag/v1.7.1) · Wheel verification (local evidence) · MCP registry read-back (local evidence) · Installed stdio smoke (local evidence)

### P2.2 — Warm semantic search

The published wheel passed 20 warm queries per embedder per Python version on the 500-note fixture. Each warm query embedded one query and reused 500 cached 384-dimensional vectors. FastEmbed 0.9.1 ran on the cached all-MiniLM-L6-v2 model. The launcher and commands are in performance runner (local evidence).

| Python | Injected maximum (ms) | FastEmbed maximum (ms) | Raw samples |
|---|---:|---:|---|
| 3.13.14 | 47.853 | 63.677 | Timings and embedding calls (local evidence) |
| 3.14.0 | 44.542 | 56.511 | Timings and embedding calls (local evidence) |

### P2.2 — Sentence probes

The published wheel found `architecture/ask-spurgeon-rag` in every run on the 576-note corpus, with 553 retained notes and 23 synthetic notes. Standalone peaked at **134.666 ms** and pre-parsed eval at **106.449 ms** over ten warm samples on each path. The exact December 4 source tree is still unavailable for a historical replay. Snapshot `memory-20261204T1050520300` remains the closest recorded candidate, with 578 notes before exclusions. Raw samples and corpus checksum (local evidence) · Reproduction script (local evidence)

### P4.3 — Deterministic digest

Ten fresh `ai-memory --cwd <workspace> digest --since 2026-11-28` processes per workspace matched the baseline v1.7.0 Markdown bytes. `retrieval-pilot` peaked at **236.300 ms** and `finance-workspace` at **222.843 ms**. Raw samples and hashes (local evidence)

### Five-workspace sign-off

All commands used `ai-memory --cwd <workspace> --json <command>` with the installed v1.7.1 runtime and Field Diary disabled. The linked reports retain command lines, exit codes, and results. Fleet runner (local evidence) · Rollout changes (local evidence) · Full fleet results (local evidence)

| Workspace | Offline Doctor warnings | Verify checked / broken | Agent-rule sync | Two upgrade previews | Eval score / exit |
|---|---:|---:|---|---|---:|
| agentic-memory | 14 | 33 / 0 | Pass | Empty / empty | 99 / 0 |
| retrieval-pilot | 8 | 262 / 0 | Pass | Empty / empty | 99 / 0 |
| game-workspace | 8 | 54 / 0 | Pass | Empty / empty | 100 / 0 |
| finance-workspace | 1 | 37 / 0 | Pass | Empty / empty | 100 / 0 |
| android-relay | 1 | 11 / 0 | Pass | Empty / empty | 100 / 0 |

#### Offline Doctor

`doctor --offline`. The pilot moved from 14 warnings at the checkpoint to 8. Doctor continues to surface numeric comparisons, the independent PATH installation, and the 20 distinct review proposals created when the live views were refreshed. The first fleet pass reused five older Doctor JSON filenames. The final rerun uses unique names and the historical pilot checkpoint links to its separately retained report. agentic-memory (local evidence) · retrieval-pilot (local evidence) · game-workspace (local evidence) · finance-workspace (local evidence) · android-relay (local evidence)

#### Evidence verification

`verify --check`. All workspaces had zero broken citations. agentic-memory (local evidence) · retrieval-pilot (local evidence) · game-workspace (local evidence) · finance-workspace (local evidence) · android-relay (local evidence)

#### Agent-rule sync

`sync-agents --check`. All five sync checks passed. agentic-memory (local evidence) · retrieval-pilot (local evidence) · game-workspace (local evidence) · finance-workspace (local evidence) · android-relay (local evidence)

#### First upgrade preview

`upgrade-workspace --dry-run`. All five reported an empty action map on both consecutive previews. agentic-memory (local evidence) · retrieval-pilot (local evidence) · game-workspace (local evidence) · finance-workspace (local evidence) · android-relay (local evidence)

#### Second upgrade preview

`upgrade-workspace --dry-run`. All five reported an empty action map on both consecutive previews. agentic-memory (local evidence) · retrieval-pilot (local evidence) · game-workspace (local evidence) · finance-workspace (local evidence) · android-relay (local evidence)

#### No-save eval

`eval --no-save`. All five no-save evaluations passed. agentic-memory (local evidence) · retrieval-pilot (local evidence) · game-workspace (local evidence) · finance-workspace (local evidence) · android-relay (local evidence)

The four follow-up items meet their operational acceptance criteria. The appendix preserves the archive and historical replay dependencies for future provenance checks.
