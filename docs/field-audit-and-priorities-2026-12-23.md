# Memory Fabric field audit and improvement plan

23 December 2026 · Windows · Scope limited to this checkout and direct siblings in `../`

**Fix Dream's treatment of old notes first.** In a disposable 1.8.1 candidate, the aging step overwrote evidence and review decisions. A separate live retrieval test demonstrated why age matters. The expected note scored higher than the top result but appeared at position 60 because it was historical. Increasing its lexical score would leave the problem intact.

Next, make evaluation distinguish verified, skipped and failed checks. Then make failed reads recoverable and measure bilingual recall. Keep the Markdown store, derived index, explicit repository links and task-aware startup. The data supports improving these paths before changing the storage or embedding architecture.

## What changed since the first December audit

The [December 4 audit](analysis-2026-12-multi-project-audit.md) and [remediation log](remediation-plan-2026-12.md) are historical baselines. This follow-up uses a fresh inventory and a separate usage window.

- **Adoption is broader.** Six sibling projects recorded recent calls. Together they contain 997 of the 1,045 listed sibling notes. The two additional active projects share decisions across a backend and a mobile app.
- **Agents now supply task context.** All 164 recorded context packs had a query or file scope. The six projects made 120 task-context calls and 44 combined-context calls. All six primary AGENTS files mention the task tool. Startup instruction rewrites have lower priority now.
- **Successful calls can still miss the answer.** 832 of 841 MCP calls completed successfully. Nine of 50 recorded searches returned zero hits. These are different measures. A search can complete successfully with no results, and a nonempty result can omit the needed note.
- **Maintenance needs follow-through.** The six active stores have 100 pending items, including 71 review proposals and 29 episodic items. There were 17 Dream calls and zero MCP calls to list, promote or drop reviews during the window. CLI and manual review activity are unknown.

### Sibling scorecard

The activity window runs from December 6 through December 23 before 16:39 local time (UTC−03), excluding this audit. Store and evaluation columns are a December 23 snapshot. “Cases” counts passing retrieval fixtures out of cases run. A dash means no fixture was scored.

| Primary checkout | Notes | MCP calls | Missing reads / reads | Empty searches / searches | Pending | Cases | Eval score / status |
|---|---:|---:|---:|---:|---:|---:|---|
| search-sermons | 625 | 257 | 0/96 | 3/10 | 35 | 4/5 | 94 fail |
| Controle-gastos | 149 | 340 | 2/79 | 4/27 | 33 | 5/5 | 100 fail |
| GamePilgrimProgress | 127 | 17 | 0/2 | 0/1 | 28 | 5/5 | 100 pass |
| notification-droid | 47 | 146 | 7/49 | 0/7 | 0 | — | 100 pass |
| app-calculo-ativos-exterior | 25 | 32 | 0/6 | 1/3 | 4 | — | 95 pass |
| irglobal-app | 24 | 49 | 0/9 | 1/2 | 0 | — | 94 pass |
| **Active siblings** | **997** | **841** | **9/241** | **9/50** | **100** | **14/15** | |

Five additional sibling stores had no observed MCP calls during the window. They are `app-us` (8 notes), `problema-tablet` (2), `projeto1` (10), `tcc` (15) and `ToTestMemoryAgentic` (13). All five had stale map findings and no scored fixtures. Treat these as migration examples when reopened. The engine itself had 126 notes, 39 pending proposals, 5/5 cases and a 99 fail evaluation. It is excluded from sibling totals.

## Implementation sequence

Effort ranges are planning estimates for one engineer. Each numbered item can ship separately. Start from the verified upstream revision in an isolated worktree and preserve the local benchmark and other uncommitted changes.

### 1. P0 · Preserve review and evidence state during Dream · 2–3 days

**Reproduction.** On 1.8.1, run [the candidate lifecycle step](../src/memory_fabric/storage/_dream_lifecycle.py#L27) on synthetic notes with an old `last_updated`, no successor, and the following initial states. The experiment exercised the candidate transformation only. No Dream was applied to a sibling.

| Initial state | Old note under `fine-tuning/` | Control under `decisions/` |
|---|---|---|
| `broken-evidence` | Became stale and classified as historical | Stayed broken |
| `pending` with no pending tags | Became stale and disappeared from the pending filter | Stayed pending |
| `promoted`, `dropped`, `current` | Each became stale | Each retained its status |

After 30 days the assignment at [line 64](../src/memory_fabric/storage/_dream_lifecycle.py#L64) replaces any status other than stale for eligible non-standing notes. [Evidence classification](../src/memory_fabric/storage/_evidence.py#L178) and [review listing](../src/memory_fabric/storage/review.py#L45) then consume that same field. This establishes a reproducible risk. It does not establish how many existing records were affected.

**First patch.** Restrict automatic aging to unmarked or age-owned state. Preserve explicit decisions and verifier-owned markers. Add independent freshness, review and evidence fields with a compatibility reader for legacy records. Keep successor links authoritative. Report ambiguous old records for review without guessing their previous status.

**Regression gate.** Test 29, 30 and 31 days, standing and domain roles, with and without successors. Run two candidate passes plus a disposable apply/rollback test. Broken notes must stay excluded, pending items must remain reviewable, and settled decisions must survive the round trip.

**Field acceptance.** In `search-sermons`, fixture `retrieval_case_2` expects `fine-tuning/rag-refusal-near-miss-quality-bar-2026-11-11`. It was high priority, marked stale, and had no successor in the returned metadata. The expanded search placed it 60th of 112 (score 19.62 versus 11.27 for the first hit). [Search sorts current results first](../src/memory_fabric/storage/search.py#L507). A 4,000-token task pack said `matched` and omitted it. Check the source with the project owner. If still authoritative, give it an explicit standing role and revalidate its evidence. If replaced, cite the successor and require the old note to stay out of current guidance. Keep the case open until that decision is documented.

### 2. P1 · Make evaluation outcomes explainable · 2–3 days

- [Priority detection](../src/memory_fabric/storage/hygiene.py#L263) fires at 24 high notes or 50% high in stores of at least eight notes. It trips on 33/625 in search-sermons, 31/149 in Controle-gastos and 24/126 in the engine. [The composite](../src/memory_fabric/eval/_shared.py#L60) can turn a passing average into a failure only for this named gate. Hundreds of passing metadata checks dilute other findings.
- Compare Controle-gastos at **100 fail** with notification-droid at **100 pass** despite a failed citation check and no retrieval fixture. The cited Kotlin file was tracked and deleted in the working tree at inspection time. Check the replacement or restore the citation when that work settles. A local deletion can be temporary.
- [Verification](../src/memory_fabric/storage/verify.py#L138) skips unknown linked aliases. [Evaluation](../src/memory_fabric/eval/_memory_checks.py#L218) can emit `evidence_all_resolved` even when the only citation was skipped. Confirmed with one synthetic unknown alias and the resulting skipped-only verifier shape supplied to the evaluator.

**Change.** Return explicit blocking reasons, advisory findings and coverage counts for resolved, broken, skipped and unchecked references. Mark missing fixtures as untested. Show the status and reason before the rounded score. Make the absolute high-priority count advisory by default, with a documented strict option. Use measured losses on required current guidance as a release gate. Preserve the old fields for existing CLI and MCP consumers.

**Done when** a skipped-only case cannot claim complete resolution, a required retrieval miss is visible regardless of store size, and adding 500 valid notes cannot hide the reason for failure. Snapshot the JSON, console output and exit code for both 100-point cases above.

### 3. P1 · Recover missing reads and make budget limits actionable · 2 days

All nine MCP errors were `FileNotFoundError` on [direct reads](../src/memory_fabric/storage/store.py#L428). The diary does not establish whether agents guessed paths, followed obsolete references or selected a different checkout. [Search labels](../src/memory_fabric/storage/search.py#L666) use `store:topic/name`, context keys use `store/topic/name`, and direct reads expect `topic/name`. They are easy to mix up.

- Return an additive canonical `store_path` and repository identity on granular hits. Keep display labels compatible. For valid missing paths, return a stable error code and up to three same-project suggestions. Require an explicit selection. Never silently redirect writes or cross repository boundaries.
- Five of 83 Controle-gastos packs exceeded their requested 700–900 token budgets. All five contained only steering. [Task packing](../src/memory_fabric/storage/retrieve.py#L59) preserves required instructions. Report their minimum cost and a suggested retry budget for the first eligible passage. Distinguish a budget-limited result from a genuine miss in counts-only diagnostics.
- Test round trips from search and task results to direct reads, deleted and superseded paths, duplicate names across repositories, and 700/900/4,000-token requests. Track recoveries separately from errors without logging paths or queries. Target fewer than 2% missing reads over the next 250 observed reads, down from 3.7%.

### 4. P1 · Test bilingual recall in the three uncovered projects · 2–3 days

I selected one target per project before probing the installed MCP. Each pair used the same intended note, keyword top five and a 4,000-token task pack. Numbers below are ranks. All ranked targets also reached the pack. Both misses returned `no_match` in the pack. This is a small diagnostic set, with no estimate of overall language performance.

| Project and intended note | English query · rank | Portuguese query · rank |
|---|---|---|
| notification-droid · `architecture/approved-pix-alerts` | Which approved Pix alerts are forwarded by the app? · 1 | Quais alertas Pix aprovados são encaminhados pelo aplicativo? · miss |
| Controle-gastos · `architecture/category-allocations` | How do I split a transaction across multiple categories? · 5 | Como dividir uma transação em várias categorias? · miss |
| irglobal-app · `decisions/ibkr-csv-import` | How does the app import an IBKR CSV file? · 1 | Como importar o arquivo CSV da IBKR no aplicativo? · 1 |
| app-calculo-ativos-exterior · `architecture/brokers/ibkr-csv-parser` | How does the IBKR CSV parser work? · 1 | Como funciona o parser de CSV da IBKR? · 1 |

Adding `FIN-06` to the Portuguese split question moved the target to rank one. Adding `notification relay` to the Pix question produced a match but still missed the target. The Pix note also has a broken citation. Validate its contents independently before treating it as current guidance.

**Change.** Use the existing fixture writer in the three active repositories without cases, starting with five reviewed tasks each. Add Portuguese variants to Controle-gastos. Test project vocabulary and aliases against [the lexical overlap rule](../src/memory_fabric/storage/_evidence.py#L166) before relaxing it. Include ambiguous and unrelated queries, old notes that must be excluded, and questions with no identifiers.

**Done when** all six projects run cases in both languages, the eight probes find the validated target or successor in top five and in the pack, and unrelated controls stay empty. Compare keyword and task delivery separately. A keyword hit alone cannot establish that the agent received evidence.

### 5. P2 · Close the maintenance loop · 2–3 days

- **Review queues.** The 100 active items comprise 70 contradiction proposals, one prose proposal and 29 episodic items. The [queue](../src/memory_fabric/storage/review.py#L212) already groups duplicate proposals. Show age, source, successor and reason in a bounded review digest. Start with the oldest ten proposals in each of search-sermons, Controle-gastos and GamePilgrimProgress. Record accepted, rejected and deferred outcomes before tuning detectors. Promotion can close an existing note, so preserve explicit review. Replaying the same input twice must create zero duplicates or reopen settled decisions.
- **Cross-project references.** Two backend notes cite three paths prefixed with `irglobal-app/`. All three files exist in the sibling checkout. Two are tracked there and one is a temporary handoff. Use the existing [explicit alias mechanism](../src/memory_fabric/storage/related.py#L45) and `repo:irglobal-app/services/taxYear.ts` syntax for durable targets after configuration. Replace temporary evidence with a retained source where possible. Test configured, missing and ambiguous aliases. An absent link must report an unverified reference. Keep linked search opt-in.
- **Operating target.** After two weekly reviews, report inflow, resolved count, oldest pending age and a sample of incorrect proposals by type. Avoid using an empty queue as the sole success criterion.

## Baseline, verification and rollout

**Scope.** Surveyed 38 direct directories, including 27 Git checkouts. Fifteen returned a nonempty store via MCP. Excluding this engine and three secondary worktrees sharing Git common directories left 11 primary sibling stores. Counts come from the primary checkouts only. The additional worktrees were `agentic-memory-december-acceptance`, `GamePilgrimProgress-release` and `search-sermons-qa-quote-fix`. The last returned 21 listing warnings and deserves a separate compatibility check before reuse. Nested repositories were outside this survey.

**Method.** Used MCP store listings, pending review listings and evaluation with reporting and LLM review disabled. Aggregated local Field Diary events by resolved project ID and time. No raw diary rows, personal notes or credentials are included. Counts reflect this machine and enabled recording. They cannot establish session coverage, user outcomes, or use elsewhere. A note count includes history. It is not a count of currently eligible facts.

**Version control.** Local `main` is at `cc9c73e` with substantial edits and a 1.5.0 version constant. The remote HEAD was `19cd09c` (1.8.1), ten commits ahead. The installed CLI and audit MCP reported 1.7.1. The sibling diary recorded 725 calls on 1.7.1, 107 on 1.5.0 and nine on 1.4.6. All 582 calls from December 10 onward were on 1.7.1. The field observations describe that deployment. The 1.8.1 source retains the relevant lifecycle, evaluation and search logic.

**Release hygiene.** Before changing project defaults, run a version check for the CLI, imported package and actual MCP handshake. Verify one small and one large consumer before expanding rollout. The [companion matrix](companion-ops-versioning.md) still lists engine 1.5.0 at upstream HEAD and the separate ops pack records testing against 1.4.6. Derive the engine row from the release version. Advance the tested version only after a companion smoke test. Keep the private procedures outside the public repository.

**Test evidence.** Windows, Python 3.14.0, MCP SDK 1.27.2. Both full suites used `python -m pytest tests/`. Initial runs exposed an inherited Git environment issue. A minimal environment patch and restore left Git reporting a missing empty config value. Setting `GIT_CONFIG_COUNT=0` only in the test processes removed that interference. No machine settings changed.

| Target | Result |
|---|---|
| Current edited checkout | 624 passed, 3 skipped, 152 subtests passed |
| Upstream 1.8.1 source in isolated interpreter | 626 passed, 3 failed, 3 skipped, 153 subtests passed. All failures required the missing CLI launcher. |
| Temporary install built from 1.8.1 | All 10 hook and MCP compatibility tests passed, including the three affected shell variants. Only these two modules were rerun against the install. |

The three skips covered two symlink checks and an opt-in Codex CLI test. A preliminary run that relied on `PYTHONPATH` alone loaded 1.5.0 in the MCP subprocess while the parent used 1.8.1. Use an installed build in an isolated environment for release checks. These tests did not exercise MCP SDK 2 or another OS.

**First rollout decision.** Pilot the lifecycle and evaluation changes on disposable copies or synthetic equivalents of search-sermons and notification-droid. Compare before and after with fixed timestamps, identical queries, and the same runtime. Block rollout on lost review state, broken evidence appearing as current guidance, or a lost previously passing retrieval case. Keep sibling configuration and content changes separate from engine releases.
