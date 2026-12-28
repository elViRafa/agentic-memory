# Changelog

All notable changes to **memory-fabric** are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
(0.x: minor versions may contain breaking changes, called out explicitly below).

## [Unreleased]

## [1.9.0] — 2026-12-28

> **Coordinated Upgrade Required**
>
> All CLI, MCP server, hook, and library consumers sharing a `.ai-memory/` store
> **must upgrade together** and restart long-lived processes.
>
> - Older (`< 1.9.0`) readers ignore `evidence_status: broken-evidence` and
>   `evidence_pending_rebuild: true` in Markdown, so they can still serve excluded
>   claims.
> - Older writers can overwrite explicit owner review decisions (`pending`,
>   `promoted`, `dropped`, `current`, `custom`).
> - Older Dream runs can republish excluded claims into generated views visible
>   to newer readers.
> - Derived SQLite indexes automatically migrate from **schema v6 → v7** in place
>   on first open (preserving cached semantic embeddings), and older v6 binaries
>   decline to mutate a v7 database.
>
> **Upgrade / Rollback steps:** (1) pause clients, scheduled jobs, and hooks and
> save a complete restorable baseline; (2) upgrade every CLI/MCP/library
> consumer together and restart long-lived processes; (3) run `ai-memory verify`,
> apply reviewed findings (`--apply`), preview and apply Dream, and inspect
> generated maps; (4) on downgrade, reconcile intervening edits and restore a
> complete compatible baseline (a Dream snapshot rollback is an overlay and can
> leave later additions in place). See `README.md` → **Upgrade and rollback**.

### Added

- **Separate verifier exclusion (`evidence_status: broken-evidence`).** When an
  owner review occupies `review_status`, verification records broken-evidence
  exclusions separately without discarding owner decisions.
- **Generated-view invalidation (`evidence_pending_rebuild: true`).** Applied
  verification marks affected generated maps and indexes until Dream rebuilds
  them, and retries incomplete invalidations.
- **Timestamp-only closure projection (`closed-without-successor`).** Notes with
  `closed_at` and no `superseded_by` emit a labeled historical pointer instead of
  current guidance.
- **SQLite index schema v7 in-place migration.** Upgrading from v3–v6 clears
  `rank_body_offset` to force full status re-projection (`broken-evidence`,
  `closed-without-successor`) without triggering `ON DELETE CASCADE` on cached
  semantic embeddings. Interrupted migrations remain resumable on retry.
- **Canonical read references & verified recovery.** Search hits include `cwd`
  and `store_path`; task packs add `store_references`; missing reads return up
  to 3 current same-project `suggestions` with `retry_from` verification.
- **Budget-limited recovery metadata.** Task packs expose
  `mandatory_steering_tokens` and `suggested_retry_budget` for `budget_limited`
  responses.
- **Explicit evaluation gates & coverage.** Evaluation adds `blocking_reasons`,
  `advisories`, and `coverage.{evidence,retrieval}` (counts of `resolved`,
  `broken`, `skipped`, and `untested`). Critical broken evidence and failed
  required fixtures block even at a rounded score of 100.
- **Bilingual fallback & bounded recovery.** Preserves literal candidates in
  Portuguese/accented fallback searches and admits a bounded second pool of
  named candidates on capped fallback scans.

### Changed

- Dream aging preserves owner review and evidence state instead of overwriting
  `review_status` with `stale`.
- `ai-memory verify` defaults to read-only checks unless `--apply` is passed.
- Missing `evidence` fields are treated as untested rather than implicitly
  clearing exclusions; withdrawal requires an explicit `evidence: []`.
- Review promotion carries citations and rejects marked, retired, closed, or
  conflicting destinations.
- High-priority count ≥ 24 alone is advisory unless `--strict-priority-count` is
  enabled; high-priority share ≥ 50% (in stores with ≥ 8 notes) still blocks.

### Fixed

- Hand-edited invalidated generated maps are withheld in place rather than
  destroyed by auto-refresh or folded back into eligible notes by Dream.
- Live steering routing, `context: false` directives, and deleted cached notes
  are honored across consolidated startup caches.
- Filesystem safety guards report unreadable subtrees, abort partial index
  deletions, reject hard-linked flat/map/index targets, exclude ignored
  subtrees from successor lookup, and apply Windows case-insensitive reserved
  filename checks.
- `_invalidate_views` handles EOF `\n---` frontmatter and catches `ValueError`
  instead of crashing `verify_evidence`.
- Windows reparse-tag guards in `_shared.py` use `sys.platform == "win32"` so
  Linux `mypy` narrows platform attributes cleanly.

## [1.8.1] — 2026-12-14

### Added

- Hybrid instruction delivery uses `AGENTS.md` as the shared source. New
  projects use the hybrid layout, and existing projects can opt in with
  `sync-agents --layout hybrid`.
- Migration previews include changed paths and detect conflicts. Explicit
  migrations support private backups, review of handwritten rules, and a
  return to the legacy layout.
- `doctor` reports the active layout, instruction drift, import errors,
  and instruction size.

### Changed

- The pre-commit hook stages only paths changed by synchronization that
  had no unstaged edits.

## [1.5.0] — 2026-11-28

### Added

- **Explicit recall status.** Queried task packs report `matched`,
  `historical_only`, `no_match`, or `budget_limited` through the CLI and MCP.
- **Recall benchmarks.** The `ai-memory bench --fixture recall` suite checks
  search rank and delivered passages separately, including queries with no
  supporting evidence.

### Changed

- **Evidence selection.** Task packs require a query or open-file match for
  retrieved notes while retaining required steering. Long notes return
  query-centered passages. Stale fixes can appear as labeled historical leads,
  and closed matches can point to eligible successor notes.
- **Indexed search.** Index refresh reuses directory-entry metadata and caches
  text analysis across queries. On the controlled 500-note lexical fixture,
  warm p95 went from 293.8 ms in 1.4.6 to 65.1 ms in the candidate.

### Fixed

- Task pack section counts and token statistics reflect the rendered fragments
  after final budget trimming.
- Diary analysis counts confirmed caps on fallback scans. It reports legacy
  inferred caps separately and excludes indexed candidate counts from that gate.

## [1.4.6] — 2026-11-18

### Added

- **Close events for outdated memory.** A claim stays current until a later
  claim closes it. Optional `valid_from`, `closed_at`, and `close_kind`
  (`update`|`revision`) sit beside `last_updated` and `superseded_by`.
  `write_memory_store` accepts `supersedes:` (argument or leading body line)
  and only closes when the writer is at least as entrenched and its
  `valid_from` is not earlier than the target's.
- **Contradiction / prose review queue.** Dream queues detector hits and
  prose-only "superseded" claims as pending reviews; `promote_review` is what
  writes `superseded_by`. Index frontmatter shows open review count instead of
  truncated polarity spam.
- **Live posture slice.** Packs keep the latest dated section of a
  `current-posture` / `role: posture` file; sibling `*next-session*` files the
  live slice still names stay open.
- **Claim-level contradiction heuristics.** Advisory detection compares
  claims (not whole-file digit bags), aligns numbers by head/unit, adds
  Portuguese polarity cues and a `replacement` kind, scans up to 150 files
  per top-level category, and caps pair work with inverted indexes so doctor
  and dream stay fast. No new dependencies; still never writes `superseded_by`
  on its own.
- **Index-backed `keyword_search`.** When `.ai-memory/private/index.db` is
  available, search ranks the full local corpus with corpus-wide BM25 IDF
  instead of truncating at the first 200 ripgrep/Python hits. Ripgrep and the
  Python scan remain the fallback when the index is missing.
- **Optional semantic search.** Extra `memory-fabric[semantic]` (fastembed)
  blends cosine similarity for paraphrase hits. Absent the extra, or with
  `MEMORY_FABRIC_SEMANTIC=0`, search stays lexical. Tests inject an embedder
  so CI never downloads a model.
- **Diary search gate.** `ai-memory diary analyze` fails a project when
  content-token `search.run` rows show a high zero-hit rate or repeatedly hit
  the 200-candidate scan cap.

### Changed

- **Age is not truth for standing roles.** Dream no longer stamps steering,
  decisions, schemas, or architecture `review_status: stale` only because
  `last_updated` is older than 30 days, and clears existing age-only stale on
  those roles when `superseded_by` is empty. Standing roles do not decay by
  edit age in ranking. Age-only stale steering packs its full body.
- **Closed facts stay visible as history.** Maps, search (index and ripgrep
  fallback), `read_memory_store`, and task packs label closed hits with
  `Closed by <successor>` instead of dropping the link. Episodic journals and
  failures leave no-query constraint packs.
- **Merge driver / CLI resolution.** Prefer a verified absolute `ai-memory`
  binary (and user-site Scripts) over a broken PATH shim so hooks and merges
  keep working when Scoop/uv shims shadow the install.

### Fixed

- **Docs truth.** README no longer claims context never slices a file; query
  packs truncate oversized notes to a per-file share. ROADMAP marks the
  no-query 150 ms latency budget and the SSH field code items as shipped.
- **Journal docstring.** Session journals are history; deep dream folds
  `episodic/commits/` after 14 days and does not auto-fold session journals
  at 7 days.

## [1.4.5] — 2026-11-02

### Added

- **Field diary pack.** `ai-memory diary pack [--from|--to|--out]` builds a
  local shareable folder under `field-packs/field-<UTC stamp>/` from diary
  JSONL (allowlisted counts, redacted queries only when already present, no
  store bodies, no upload).
- **Maintainer analyze.** `ai-memory diary analyze [--pack|--diary|--project]`
  scores posture-slot inclusion, steering share, priority-inflation shape,
  tool failure rate, and top redacted queries per `project_id`. Exit 1 on
  gate failures.
- **`posture_slot` on `context.pack`.** Closed label `absent`|`included`|
  `omitted`|`unknown` so packs can measure live posture pinning without
  recording section paths.

### Fixed

- **Live posture pinning.** Context packs always pin the newest eligible
  `current-posture` / `role: posture` file after steering. Sibling
  `*next-session*` notes are demoted with `superseded_by` on posture write
  and dream; superseded entries hard-omit from packs.
- **Eval posture and inflation gates.** Built-in `current posture` pack probe
  when a posture file exists; `priority_inflation` fails the composite score.

## [1.4.4] — 2026-10-13

### Changed

- **Public artifacts.** Repository history was reset to a single root commit;
  field documentation uses generic workspace labels only. PyPI **1.4.3** should
  be yanked after installing **1.4.4** (see `scripts/pypi_yank_version.py`).

## [1.4.3] — 2026-10-13

### Fixed

- **Sentence search.** `keyword_search` matches content words (stopwords removed,
  accents folded) instead of requiring the whole query as one fixed phrase.
  A file that also contains the phrase ranks above a partial token match.
  Ripgrep ORs those tokens; the Python fallback does the same when `rg` is absent.
- **Eval sees a sentence miss.** `retrieval_quality` probes one store file
  with a sentence of its content words, with no retrieval fixture file.
  A phrase-only search fails that check.
- **MCP server version.** Initialize reports `memory_fabric.__version__`,
  not the MCP SDK version.
- **Contradiction pack tokens.** The index pack stays within the eval token
  cap as well as the five-entry cap.
- **Query packs.** A queried episodic file or other large note takes less
  than a quarter of the budget.
- **Stale index noise.** Doctor reports one missing-index warning with a
  count and a short sample.

### Added

- **SSH field record.** [FIELD_SSH_2026-10.md](FIELD_SSH_2026-10.md) stores the
  2026-10-13 check of remote SSH field installs (MCP healthy, sentence search
  empty, eval blind to that miss).
  [PLAN_SSH_FIELD_IMPROVEMENTS.md](PLAN_SSH_FIELD_IMPROVEMENTS.md) is the
  build list for later sessions.
- **Search diary counts.** `search.run` records `token_n`, `content_token_n`,
  `candidate_n`, and `phrase_hit` without storing the query text at `counts`.
- **Journal vs session end.** `write_session_journal` records `journal.written`.
  `checkpoint.session_end` stays on the stop hook, so an unjournaled session
  is visible. Tool failures record `error_code` for `cannot append` and
  `cwd does not exist` without the path.
- **Doctor.** Warns when a Cursor project (`.cursor/` or `AGENTS.md`) has no
  `.cursor/hooks.json`. Doctor does not install the file. A large absolute
  high-priority count warns even when high is under half the store. One
  warning names an older project venv and MCP server.
- **Stop hook.** Cursor `stop` still runs `guard-journal`, and runs a light
  dream when `memory-store/index.md` is missing store paths, including during
  the light-dream cooldown.
- **Agent instructions.** A sentence is a `keyword_search_tool` query.
  `context_for_task_tool` packs a file into a token budget.

## [1.4.2] — 2026-09-21

### Fixed

- **Contradiction pack spam.** Polarity IDF drops vocabulary tokens (`lora`,
  `cpt`), same-topic / successive-version / bugs-vs-other gates cut false
  hits, and `index.md` keeps at most 5 pack entries. Full advisory list goes
  to gitignored `evals/contradictions.json`.
- **Stale / superseded lose retrieval.** `review_status: stale|broken-evidence`
  and `superseded_by` hard-downrank in `blended_score` (context + search).
- **Eval measures the pack.** Retrieval fixtures support
  `must_include` / `must_exclude` via `read_combined_context`;
  `contradiction_pack_hygiene` fails when index ships >8 contradiction
  strings. Empty `ubiquitous-language` is now a fail. Index-only dream
  score deltas are not counted as quality wins.
- **Dream artifact churn.** Applied dreams prune leftover candidates
  (`keep_candidates=0`); no-op dreams discard their snapshot/candidate;
  light-dream cooldown (`MEMORY_FABRIC_DREAM_COOLDOWN_MINUTES`, default 5)
  skips when the store is unchanged since the last apply.
- **Doctor smells.** Stale-only `decisions/`, off-topic failures, and
  ADR-shaped diary-prefix files are warned.

### Added

- **Almost-real field pack smoke.** `scripts/field_pack_usage_smoke.py` seeds a
  search-sermons-shaped store (no domain copy) and asserts pack/ranking/dream
  gates; `tests/test_field_pack_usage_smoke.py` wraps it for CI.

## [1.4.1] — 2026-09-05

### Fixed

- **Query packs no longer spend the budget on generated maps.** With a
  query, maps are down-ranked and capped so granular hits (the files the
  query is for) win. `context_for_task` uses the SQLite index like startup.
- **Live handoffs outrank finished waves.** Ranking boosts
  `next-session-handoff` / `current`, penalizes `*-complete` and `-v2-`
  copies, and uses a 14-day recency half-life on handoff-like keys.
- **Write path stops reproducing field-store rot.** Timestamp-only
  summaries are derived from the body; `*-complete` paths store as `low`;
  resolved bodies cannot stay `high`; doctor/eval warn on high-priority
  inflation, placeholder steering, and weak store summaries.
- **CUDA OOM wordings collapse** onto one failure entry. Custom store
  prefixes (`fine-tuning/`, `pretraining/`) are diary roles instead of
  `other`. `search.run` records `backend` even when `hit_n` is 0.

## [1.4.0] — 2026-08-18

### Added

- **Local field diary (opt-in, no upload).** `ai-memory diary approve` is a
  human-only consent step that records operational counts on this machine.
  Default remains off. `diary revoke`, `mute` / `unmute`, `status`,
  `checkpoint`, and `wipe` manage it. `MEMORY_FABRIC_DIARY=0` is a kill
  switch; `=1` does not approve. Nothing is sent to the internet.
- **Field-diary recording (slice 2).** When approved, `read_combined_context`
  and `context_for_task` persist `PackStats` (role histograms, token buckets,
  `budget_fit`) as local JSONL. Search, session start/end, MCP tool calls, and
  `ai-memory diary checkpoint` write the same diary. Default `counts` level
  never stores query text or store slugs.

### Fixed

- **Field-diary consent tests on macOS/Windows.** Assertions compared the
  unresolved tempfile path to `get_global_root()` (which `resolve()`s
  `MEMORY_FABRIC_HOME`), so they failed on `/var` → `/private/var` and on
  Windows 8.3 `RUNNER~1` vs `runneradmin`.
- **Compact omission notice dropped under tight budgets.** The packer reserved
  the raw notice string, then the over-budget trim popped the formatted
  `omission-notice` fragment first. `omitted_sections` was set with no
  "more sections omitted" line — a Windows-only flake that blocked the v1.3.1
  Release publish. The notice is now reserved at its formatted size and kept;
  competing maps are dropped instead.

## [1.3.1] — 2026-08-18

### Fixed

- **CI lint badge.** `ruff check` failed on unsorted imports in `server.py`
  after the review-tool TypedDicts were added. All 12 test-matrix jobs and
  `ai-memory verify` already passed; this is the import-order fix so the
  README/PyPI CI badge goes green.

## [1.3.0] — 2026-08-15

Behavior change: no-query `read_combined_context` is now **maps-first** (steering
+ generated maps + `memory-store/index.md`). Granular store bodies are no longer
dumped at session start. Set `MEMORY_FABRIC_STARTUP_MODE=full` to restore the
previous dump. Combined context now stays at or under its stated token budget
(always-on steering may still exceed a tiny budget and is named in a warning).

### Added

- **Honest token budget (R0).** Combined context never emits a wall of per-section
  omission stubs after the budget is gone — one compact line plus the structured
  `omitted_sections` list. Steering that eats more than half the budget is named
  in a warning. Query ranking keeps priority and recency. A single file cannot
  claim more than 25% of the budget (`MEMORY_FABRIC_FILE_SHARE_CAP`). Keyword
  search excludes `candidates/`, `snapshots/`, `private/`, `evals/`, and
  `memory-store/index.md` on both backends.
- **Shared Unicode BM25 ranker + frontmatter index (R1).** Okapi BM25 with IDF
  serves both `read_combined_context` and `keyword_search`. Maps-first is the
  no-query default (`MEMORY_FABRIC_STARTUP_MODE=full` restores the old dump).
  New `context_for_task` MCP tool and `ai-memory retrieve` CLI. Per-commit
  captures are never included in a no-query bundle.
- **Cursor lifecycle hooks (R2).** `ai-memory install --client cursor --with-hooks`
  writes `.cursor/hooks.json` (`sessionStart`, `stop` with `loop_limit`,
  `preCompact`, `preToolUse`, `beforeReadFile`). Raw file-tool writes into
  `.ai-memory/` are denied with a redirect to `write_memory_store_tool`.
- **Map auto-regen, verify CI, doctor freshness, summary ban (R3).** Store writes
  refresh the touched category map. `repo:` citations are skipped, not broken.
  `doctor` warns on stale deep dreams, pending-review piles, stale candidates,
  and high-priority entries that look resolved. Generic summaries (`Contexto`,
  `Memory: <title>.`) are derived at the write boundary.
- **Unicode slugs, structured failure signatures, review queue, skills index (R4).**
  `seção de importação` → `secao-de-importacao`. The same `IntegrityError` in
  two languages collapses. `ai-memory review --list/--promote/--drop` drains
  pending captures. `sync-agents` emits `.agents/skills/INDEX.md`.
- **Thin Cursor rule, skip-startup-dump, agent router (R5).** Always-on
  `memory-fabric.mdc` is Rule 0 + startup/write/retrieve pointers.
  `MEMORY_FABRIC_SKIP_STARTUP_DUMP` is implemented and defaults on when the
  MCP context resource was served this session.
- **`retrieval_quality` eval category (R6-1).** Driven by
  `.ai-memory/evals/retrieval.yaml`; an intentional ranking regression fails CI.
- **Coding-memory benchmark (R6-3).** `ai-memory bench` scores memory-on vs
  memory-off retrieval on a field-inspired fixture (CAD vs system columns,
  `test_*.py`, no DRF, PRD 0008/0009 reversal). Extractable runner lives at
  `benchmarks/coding-memory/`. No LLM required.
- **Full contradiction detection (R7-3).** Dreaming and `doctor` flag polarity
  clashes and named decision reversals as well as numeric Jaccard conflicts.
  Conflicts are surfaced for review; nothing is deleted or auto-chosen. Deep
  dream can ask the already-configured LLM about remaining overlapping pairs.

> Two bugs reported against v1.2.0 and reproduced against a real repo merge. Both
> ended the same way: memory files that the merge driver was supposed to protect
> got corrupted, or the driver never ran at all.

### Fixed

- **An empty ancestor no longer takes the pure-append fast path.** When two
  branches each *created* the same memory file, the common ancestor is `""` — and
  every string starts with `""`, so `resolve_conflict` took the "both sides
  appended to a shared prefix" path with no shared prefix at all, then ran
  whole-file line dedup across two unrelated bodies. On record-structured files
  (`episodic/commits/<date>.md`), where every record repeats `**Files:**`,
  `- source: passive-capture`, and its ``` diffstat fences, that deleted the
  second and later copies of each marker: every record after the first lost its
  file list and its diffstat, which then bled into the file list as loose text,
  compounding on each later merge. The fast path now requires a non-empty
  ancestor, so add/add merges fall through to the block merge that was already
  correct.
- **Commit-capture logs merge by record, not by line.** Line-level dedup is the
  wrong tool for them in both directions: exact match strips the boilerplate that
  gives each record its structure, and the fuzzy `_jaccard_similar` pass drops
  file paths and diffstat lines that are merely *word-similar* to one already
  kept — legitimately distinct content. Paths under `episodic/commits/` now
  always merge through `_merge_blocks`, whose unit of identity is the commit hash
  in the record heading.
- **Passive capture no longer guarantees a permanently dirty tree.** Capture runs
  from the post-commit hook, so the record for commit N could only be committed by
  commit N+1 — with a shared `episodic/commits/<date>.md`, that tracked file was
  modified-but-uncommitted between every pair of commits, and git aborts a pull
  into one (`error: Your local changes to the following files would be overwritten
  by merge`) *before* any merge machinery runs. The tool created the precondition
  that disabled its own merge driver. Capture now writes one file per commit at
  `episodic/commits/<date>/<short-hash>.md`: a new untracked file, which git
  merges straight over, and which two developers can never both write.
  `_write_markdown_if_changed`'s P-15 guard could not help here — capture's output
  is genuinely new content every run, not a no-op rewrite of a generated view.
- **The post-commit hook no longer runs `dream --mode light --apply`.** Dreaming
  rewrites the generated views — `index.md`, `memory-store/index.md`, the root
  maps — which are tracked files, so it re-dirtied the tree on every commit on
  every machine, exactly the abort above and a pure conflict surface for files
  that are regenerated anyway. The hook captures and nothing else; the views stay
  fresh via the client lifecycle hooks (session end, pre-compaction) and
  `ai-memory dream` by hand.

### Changed

- **Passive commit captures are listed once per day in `memory-store/index.md`.**
  One row per commit would have turned the discovery index — regenerated on every
  branch — into the largest churn surface in the repo, for no navigational gain.
  The grouped row carries the day, the commit count, and the first few subjects.
  `ai-memory doctor`'s index-consistency check uses the same grouping, so the two
  cannot drift.
- **The weekly roll-up (`dream --mode deep`) walks both capture layouts.** Stores
  written before this release keep their `<date>.md` day files; a single roll-up
  folds those and the new per-commit records together under one `## <date>`
  heading. Emptied day directories are removed; a record that cannot be parsed is
  still never deleted, and now keeps its directory alive.
- **The merge driver is registered PATH-first.** The per-clone `.git/config` entry
  used to hardcode the absolute interpreter path of whichever venv ran
  `init --merge-driver` — which breaks silently the moment that venv is moved,
  rebuilt, or the clone is copied, leaving git to write conflict markers into
  memory files with no indication why. The registered command now resolves
  `ai-memory` from PATH and falls back to the absolute path only if PATH has none.

### Added

- **`ai-memory doctor` checks that the registered driver command actually
  resolves.** The third silent failure mode alongside the two half-installed
  states it already reported: declared *and* registered, but pointing at an
  interpreter that no longer exists. `merge_driver_status` gained `command` and
  `command_ok`, and `active` now requires all three conditions. Any later
  `ai-memory init` repairs an unresolvable registration the same way it already
  filled in a missing one.

## [1.2.0] — 2026-07-29

> Memory that survives a team. Reported from a multi-developer project: every
> merge produced conflicts in `.ai-memory/` — `failures.md`, `index.md`, and the
> episodic day file both developers had journaled into.

### Added

- **`ai-memory resolve-conflicts`** — resolves the conflicted `.ai-memory` files
  of an *in-progress* merge and stages them, reading the three sides from the
  index stages git already recorded. The merge driver only helps people who
  registered it *before* merging; this is the way out for a team that is already
  sitting in a conflicted merge, with no need to redo it. Files that need a human
  are left untouched, reported, and make the command exit non-zero.
- **`ai-memory doctor` now warns when the merge driver is half-installed.**
  `.gitattributes` is committed and shared, the driver command is per-clone by
  git's design — so a teammate's fresh clone silently falls back to textual
  merges. Doctor names the gap and the fix in both directions (declared but not
  registered, registered but not declared).
- **Any `ai-memory init` registers the driver in a clone that already declares
  it.** Closes the same gap from the other side: the person who ran
  `init --merge-driver` commits `.gitattributes`, and everyone else picks up the
  local half without having to know it exists.

### Fixed

- **`memory-fabric[mcp]` installs a working server again.** The MCP SDK's 2.0.0
  release removed `mcp.server.fastmcp`, which `server.py` is built on. The
  dependency was an open `mcp>=1.0.0`, so every fresh install from the day 2.0.0
  shipped silently resolved to the new major and got an MCP server that could
  not start — `FastMCP` fell back to `None` and the tools were unavailable. It
  also turned CI red on unchanged commits, which is how it was found. Pinned to
  `mcp>=1.0.0,<2`; porting to the 2.0 API is separate work.

### Changed

- **Generated views never conflict.** The root maps (`generated: true`) and the
  two discovery indexes are derived from `memory-store/` and rebuilt on every
  Dreaming run, so a textual conflict in one was never worth a human's attention.
  They now union-merge. The merged file is re-stamped (`body_hash` recomputed,
  `store_fingerprint` blanked) so the next `regenerate_maps` rebuilds it from the
  store instead of mistaking the merge for a hand edit and folding the union into
  `memory-store/` as a permanent memory.
- **Store entries merge block by block.** The driver previously required both
  sides to be pure appends onto a shared prefix, and deferred everything else to
  a textual conflict. It now merges per `##` entry, which covers the shape two
  agents produce on a shared branch: separate new session entries in the same
  episodic day file, plus an edit to an older entry. Only a single entry rewritten
  on *both* sides — a real disagreement — still goes to git's textual merge.
- The driver is now registered with git's `%P` placeholder, so it knows the real
  pathname being merged. Clones registered before this keep working; `index.md` is
  recognized from its frontmatter as well as its path.

## [1.1.2] — 2026-07-27

> Graceful degradation: an agent that cannot reach the MCP tools now has a
> sanctioned way to skip the memory protocol without discarding the project
> rules that ship in the same file.

### Fixed

- **The memory protocol now yields cleanly when the MCP server is absent.**
  Reported from a consumer project running 1.1.1: on a machine where the
  memory-fabric MCP server was never configured, agents read the generated
  instruction file, hit *"MANDATORY STARTUP: You MUST call
  `read_combined_context_tool` … No exceptions"*, could not comply, and
  fixated on the missing server — one concluded the entire file was
  inapplicable and fell back to its own native memory, taking the project
  directives in that same file down with it. `MEMORY_INSTRUCTIONS` now opens
  with rule 0: if the tools are not available, skip the memory protocol
  entirely, do **not** substitute another memory system, and keep obeying the
  Project Directives regardless. It reaches every generated artifact —
  `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`,
  `.agents/rules/memory-store.md`, `.cursor/rules/memory-fabric.mdc`,
  `.windsurf/rules/memory-fabric.md` — because they all compose the same
  constant, and `sync-agents` refreshes marker-managed blocks in place, so
  files written by 1.1.x pick the clause up on the next sync. The startup
  rule's "No exceptions" — the exact sentence the agent got stuck on — now
  names rule 0 as the one sanctioned way out, so the two rules don't have to
  be adjudicated by the reader.
- **`doctor` no longer nags about an empty legacy root map.** A map section
  without `generated: true` was flagged as legacy hand-written content on
  every run, even when the file was an empty stub or the untouched init
  starter template (reported for `decisions.md` with an empty
  `memory-store/decisions/`). `ai-memory migrate` skips exactly those files,
  so no command could ever clear the warning. Doctor now mirrors migrate's own
  skip rules and flags only bodies migrate would actually extract from; the
  next Dream stamps the stub `generated: true` on its own.

### Added

- **`doctor` warns when generated agent files are gitignored.** The generated
  files are the entire delivery mechanism — ignored and untracked, they are
  regenerated locally forever while teammates, CI agents, and Copilot on
  another checkout receive neither the memory protocol nor the project
  directives, with nothing in the system noticing. `git check-ignore` (index
  aware, so force-added files are correctly treated as delivered) now reports
  the affected paths. Silent outside a git repo and when git is unavailable.
- **Project directives lead the shared user files.** A directives block that
  is not yet present in `AGENTS.md` / `CLAUDE.md` /
  `.github/copilot-instructions.md` is inserted *above* the
  memory-fabric:instructions block, so an agent that legitimately skips the
  memory protocol has already read the project rules. Blocks that already
  exist are never relocated — sync keeps rewriting them where the file has
  them, so existing installs see no reordering.

### Changed

- **`--json` is accepted after the subcommand.** `ai-memory doctor --json` was
  a parse error; only the global position (`ai-memory --json doctor`) worked.
  Both forms now work, including nested store commands
  (`ai-memory store list --json`). The global form is unaffected — the
  subcommand flag uses a suppressed default so it cannot reset it.

### Notes

- Sync/context routing semantics are untouched.
- Marker-block round-tripping stays byte-stable for content outside the
  markers, in both insertion positions: the blank-line separator is stripped
  from whichever side it was added to, so insert → remove → re-insert restores
  the file exactly.
- The clause reads "Any Project Directives block (in this file, or in a
  generated `project-directives` rule file)" rather than "below", since the
  directives block now leads the shared files and lives in a separate file for
  the Cursor/Windsurf/`.agents` rule sets.

## [1.1.1] — 2026-07-24

First published release of the 1.1 line. 1.1.0 was tagged but never
published — its release run failed on a test that compared a raw temporary
path against the canonical one storage returns, so every macOS and Windows
job failed and the publish steps were skipped. The tag could not be moved,
so the fixed tree ships as 1.1.1. **The user-facing feature set is exactly
the 1.1.0 entry below**; nothing was added or removed.

### Fixed

- **Path canonicalization in the `sync-agents` test suite.** The suite
  compared `would_change` paths against an unresolved `tempfile` root, which
  only matches where the temp root has no alias — it broke on macOS
  (`/var` → `/private/var`) and Windows (8.3 short name `RUNNER~1` vs
  `runneradmin`). The temp root is now resolved once in the shared `setUp`.
- **`ruff format` compliance for Markdown code blocks.** ruff 0.16 formats
  Python blocks embedded in `.md` files, so the repo-wide format check began
  failing on fenced examples in `plan.md`. Reformatted; no content change.
- **Temp-directory teardown race in the merge-driver integration test.** Git
  could still be writing `.git/objects` when the temp tree was removed,
  surfacing on macOS as `OSError: [Errno 66] Directory not empty`. Auto-gc is
  disabled in the test repo and a lost cleanup race no longer fails the test.

No source changes — `src/` is byte-identical to 1.1.0 apart from the version
string.

## [1.1.0] — 2026-07-24

> Project directives: user-created, hand-curated development guidelines that
> `sync-agents` distributes to every agent vendor as plain committed files.

### Added

- **Routing frontmatter on steering sections.** Two optional boolean keys:
  `sync` (include the directive in the per-tool files generated by
  `sync-agents`; default `true`) and `context` (inject as Tier 0 into
  `read_combined_context`; default `true` only for the built-ins
  `framework-rules`/`ubiquitous-language`, `false` for user directives —
  file-reading agents already receive the synced copy, so double-injection
  would waste context). Schema version stays `1.3` (additive optional keys);
  `doctor` and the write path reject non-boolean values.
- **`sync-agents` composes project directives into per-tool files.** All
  `sync: true` steering sections (frontmatter stripped; built-ins first, then
  alphabetical) are assembled into one document written as
  `.agents/rules/project-directives.md`, `.cursor/rules/project-directives.mdc`,
  and `.windsurf/rules/project-directives.md`, plus a marker-managed block in
  `AGENTS.md`, `CLAUDE.md`, and `.github/copilot-instructions.md` — so
  AGENTS.md-only readers (Codex, OpenCode, Gemini) finally get the project
  directives. Deleting the last `sync: true` directive removes the generated
  files and marker blocks again (clean teardown). The result dict gains
  `directives_synced`.
- **`sync-agents --check` (CI drift gate).** Computes every target's would-be
  content, writes nothing, and exits 1 listing the out-of-sync paths (honors
  `--json`); exit 0 when clean. The pre-commit hook keeps running the writing
  sync.
- **`doctor` guardrails for the directive tier.** (1) Warns when the
  always-loaded context surface (global Tier 0 file + all `context: true`
  steering sections) exceeds a token budget (default 3000, overridable via
  `MEMORY_FABRIC_DIRECTIVE_BUDGET`), sizing the `sync: true` block separately.
  (2) Detect-only secret scan over hand-curated steering files (hand edits
  bypass write-path redaction) — warns, never rewrites. (3) Flags fabric
  headings outside the managed markers in `AGENTS.md`/`CLAUDE.md`/copilot as
  stale pre-1.1 blocks to delete by hand.
- **Project directives exception in the agent instructions.** `role: steering`
  files in `.ai-memory/` are hand-curated policy that humans and agents MAY
  edit directly with file tools (review via MR); everything else in
  `.ai-memory/` remains MCP-tools-only. After editing, run
  `ai-memory sync-agents` (or rely on the pre-commit hook).
- **CLI demo GIF** (`docs/demo-cli.gif`), rendered from a real `ai-memory` session
  (init → write a memory → commit auto-captures → status) and embedded in the README.

### Changed

- **Shared user files are now managed via marker blocks.** The fabric protocol
  content in `AGENTS.md`, `CLAUDE.md`, and `.github/copilot-instructions.md`
  lives between `<!-- >>> memory-fabric:instructions >>> -->`-style markers
  (same pattern as the installer's TOML blocks); `sync-agents` replaces only
  the content inside its markers and preserves everything outside them
  byte-for-byte — fixing the pre-1.1 bug where the heading-to-EOF regex
  clobbered user content below the fabric block. Legacy unmarked blocks in
  `CLAUDE.md`/copilot are wrapped in markers once on the next sync; a stale
  unmarked block in `AGENTS.md` is never rewritten (doctor flags it instead).
- The pre-commit hook's `git add` list now covers the project-directives
  outputs and `AGENTS.md`, and stages deletions (`git add -A`) so teardowns
  are committed too.

## [1.0.0] — 2026-07-17

> Store-first model finalized. This release removes the hand-write path for
> fact/map sections — **breaking** for any client that wrote facts to flat root
> sections; migrate that content with `ai-memory migrate`.

### Added

- **Launch-prep community files (ROADMAP Phase 6):** `LICENSE` (MIT — the file was
  missing even though `pyproject.toml` and the README declared MIT), `CONTRIBUTING.md`,
  `SECURITY.md`, GitHub issue templates and a pull-request template, a `DEMO.md`
  storyboard for the 90-second cross-tool demo, and an explicit "no telemetry"
  guarantee in the README, `SECURITY.md`, and `CONTRIBUTING.md`.
- **`ai-memory doctor` flags legacy hand-written root sections.** A map-category
  file without `generated: true` frontmatter (pre-migration hand-written content)
  now produces a warning pointing to `ai-memory migrate`. Clean on a fresh `init`
  and on a migrated store.

### Changed

- **Store-first flat write path narrowed to the directive tier (ROADMAP Phase 2.3,
  v1.0).** `write_local_memory_tool` now rejects writes to the generated root map
  sections (`index`, `architecture`, `decisions`, `debt`, `schemas`) and to
  arbitrary fact sections, pointing the caller at `write_memory_store_tool` (then
  `dream_tool` to rebuild the maps). Only steering sections — `framework-rules`,
  `ubiquitous-language`, or content/files declaring `role: steering` — remain
  writable through this tool. This closes the last hand-write path that let
  generated maps rot. The internal `write_local_memory` engine is unchanged (map
  regeneration and `ai-memory migrate` still use it); enforcement is at the MCP
  tool boundary, its only production caller. **Breaking for any client or agent
  that wrote facts to flat map sections** — migrate that content with
  `ai-memory migrate` and write new facts with `write_memory_store_tool`.

### Fixed

- **Post-commit hook no longer traps the working tree in a capture loop**
  (`storage/capture.py`, issue #5). The post-commit hook writes an episodic
  record for each commit, which dirties the tree; committing that memory used to
  be captured in turn, re-dirtying the tree, so no follow-up commit ever reached
  a clean state and a push stayed blocked behind it. `capture_commit` now skips
  commits whose files are entirely under `.ai-memory/` (`skipped_reason:
  "memory-store bookkeeping commit"`), so a single commit of the captured memory
  reaches a clean tree. Commits that mix code and memory changes are still
  captured — only pure memory-bookkeeping commits are skipped.

## [0.8.2] — 2026-07-16

### Added

- **Capture filter** (`storage/capture.py`) — `capture_commit` skips noise commits by
  default (merges, `[bot]` authors, `chore:`/`style:`/`ci:`/`build(deps)` prefixes,
  lockfile-only changes), audibly: a `skipped_reason`, a warning, and a
  `commits_skipped` counter in `ai-memory status`, never a silent no-op.
  `ai-memory capture --no-filter` opts back into capturing everything.
- **Episodic roll-up** (`storage/consolidation.py`) — `ai-memory dream --mode deep` folds
  `episodic/commits/` daily files older than 14 days into weekly
  `week-<iso-year>-w<ww>.md` summaries (`review_status: consolidated`), so passive
  capture's residual accumulation has a real destination instead of growing forever.
- **Client lifecycle-hooks writer** (`client_hooks.py`, new) — `ai-memory install
  --client <claude-code|gemini-cli|codex> --with-hooks` wires SessionStart (marks the
  session, injects a short context reminder), Stop (`guard-journal`, blocking), and a
  pre-compaction checkpoint (non-blocking `dream --mode light --apply`) into each
  client's own hook config. Each client's schema was verified directly (official docs
  for Gemini CLI, source code for Codex CLI since its docs 403'd on every fetch) rather
  than assumed from Claude Code's shape, even where they turned out to match. Found and
  fixed along the way: `guard-journal` was printing its block reason to stdout only, but
  every client reads the exit-2 feedback from stderr exclusively.
- **Capture-rate benchmark** (`scripts/capture_rate_benchmark.py`) — scripts a
  non-cooperative simulated agent through 20 sessions per mode: 0% session-journal rate
  with no enforcement, 100% with the Stop hook wired in, commit capture steady at 100%
  either way (it's unconditional on the git hook, not the client-side session hooks).
  Regression-guarded in `tests/test_capture_rate_benchmark.py`.

See [`ROADMAP_CAPTURE_HOOKS.md`](ROADMAP_CAPTURE_HOOKS.md) for the full design record.

## [0.8.1] — 2026-07-14

> `v0.8.0` was tagged and pushed but never published: its release CI caught a
> pre-existing test bug before the publish step ran (same class the project
> has hit before — a test asserted an app-returned resolved path against a
> raw, unresolved temp path; failed only on the Windows runner's 8.3 short
> name). Per the `v0.4.0`→`v0.4.1` precedent below, the tag isn't force-moved;
> `v0.8.1` carries the same migration-tooling changes plus the fix.

### Fixed

- `tests/test_migrate.py::InitScaffoldTests::test_init_scaffolds_store_categories`
  compared `initialize_memory_fabric`'s resolved `files_created` paths against
  an unresolved temp path — passed locally, failed on Windows CI.

### Added

- **`ai-memory migrate`** — one-shot, human-supervised conversion of legacy
  hand-written flat sections (`architecture.md`, `decisions.md`, …) into
  granular `memory-store/` entries (ROADMAP Phase 2.2, the last v1.0 blocker).
  - Heading-based heuristic split: chunks are verbatim source text — nothing
    is rephrased or dropped, by construction. Fence-aware (a `## ` inside a
    code block is content, not a boundary).
  - LLM-assisted *naming only* (store_path/title/tags) when a provider is
    configured; any LLM failure falls back to deterministic heuristic names
    and the migration proceeds.
  - `--dry-run` prints the full plan without writing anything; `--section`
    restricts scope; `--no-llm` forces heuristic names.
  - A snapshot is taken before any write; `ai-memory rollback --to <name>`
    restores the flat sections (see the migration guide below).
  - Re-runs are resumable: entries already on disk with identical content are
    recognized (`already-migrated`) instead of duplicated; conflicting names
    get a `-migrated` suffix so existing granular memories are never clobbered.
  - After a section's entries land, the flat file flips to a
    `generated: true` map — the same view Dreaming rebuilds — so maps can no
    longer rot.
- **`ai-memory init` pre-scaffolds store categories** — `memory-store/` now
  starts with `architecture/`, `decisions/`, `schemas/`, `debt/`, `episodic/`,
  `failures/`, and `rules/` (each with a `.gitkeep`), steering an agent's first
  writes toward the right category instead of inventing one.
- This `CHANGELOG.md`.

### Fixed

- Two eval bugs surfaced by running the migration on this repository's own
  memory (both pre-dated the migration):
  - `metadata_quality` required a `section` frontmatter field on *every* file,
    including `memory-store/` entries — whose canonical write path
    (`write_memory_store`) produces `store_path`, never `section`. Store files
    are now checked for `store_path`, the same local-vs-store split
    `ai-memory doctor` already applied.
  - The eval scored `consolidated_memory.md` (the compiled Dreaming artifact,
    which has no frontmatter by design) because its ignore rule was a
    hand-copied variant that had drifted from the storage layer's; it now
    delegates to the same rule everything else uses.
- The hooks end-to-end test asserted the episodic capture filename using UTC
  "today" while capture names files after the commit's author date (local
  timezone) — the test failed every day during the hours where the two clocks
  disagree on the date (20:00–24:00 in UTC-4). It now derives the expected
  name from the commit itself.

### Migration guide — store-first (v0.8)

Applies to projects initialized before v0.6 whose root sections
(`architecture.md`, `decisions.md`, `debt.md`, `schemas.md`, or custom ones)
still contain hand-written long-form content. Fresh `init`s and already-
migrated projects need none of this.

1. **Review what would happen:**
   ```sh
   ai-memory migrate --dry-run
   ```
   Every legacy section is listed with the exact store entries it will become.
   Steering sections (`framework-rules`, `ubiquitous-language`, or any section
   with `role: steering`), generated maps, and `index.md` are never touched.
2. **Run it:**
   ```sh
   ai-memory migrate            # uses the configured LLM for naming, if any
   ai-memory migrate --no-llm   # deterministic heading-based names
   ```
   A snapshot is created first; the result reports its name.
3. **Refresh the discovery indexes:**
   ```sh
   ai-memory dream --mode light --apply
   ```
4. **Verify:** `ai-memory eval` — scores should hold or improve (see the
   reference case below); `ai-memory status` shows the new store entries.
5. **Rolling back:** `ai-memory rollback --to <snapshot>` restores the flat
   sections. Note that rollback restores overwritten files but does not delete
   the new store entries; if `.ai-memory/` is committed to git (recommended),
   `git restore .ai-memory` / reverting the migration commit is the cleanest
   full undo.

Reference case (this repository's own `.ai-memory/`, 2026-07-13): baseline
`ai-memory eval` scored **85/100** (section_coverage 65, metadata_quality 73).
`ai-memory migrate --no-llm` converted 4 legacy sections (architecture,
decisions, debt, schemas) into 15 granular store entries; after the follow-up
light dream the score was **91/100** with section_coverage at 100. The
temporary metadata_quality dip (73 → 65) turned out to be two pre-existing
eval bugs the new entries amplified, not a migration defect (see Fixed above);
with those fixed the final score is **96/100 with zero failing checks**
(section_coverage 100, metadata_quality 100).

## [0.7.3] — 2026-07-13

### Fixed

- Phase 0 hardening round (ROADMAP §2.1 Q1–Q10) — four real bugs found by
  closing the gap between "tested" and "tested at the real boundary":
  - `dream_tool`/`apply_dream_results_tool` returned `isError: True` over a
    real MCP connection when `apply=True` ran without evaluation (FastMCP
    serializes omitted `NotRequired` fields as explicit `null`); contracts
    widened to accept it, caught by new in-process MCP client contract tests.
  - A malformed flat section crashed `ai-memory dream` in both modes via the
    one index-regeneration scan loop the 0.7.2 fix didn't cover.
  - Writes crashed on existing files containing invalid UTF-8 — including
    `mode="replace"`, whose whole point is overwriting; `append` now refuses
    cleanly, `replace` recovers and warns.
  - A Windows-only cross-process race in `locking.py`: the `.lock` sidecar's
    pending-delete window made a concurrent `open()` in another process raise
    `PermissionError`; fixed with a bounded retry, verified by stress runs.

### Added

- MCP-boundary contract tests for all 17 tools; version-truth CI check;
  coverage gate (82%); cross-process corruption suite; provider preflight in
  `ai-memory doctor`; measured retrieval-latency regression budget.

### Changed

- `eval.py` (48 KB, largest module) split into the `eval/` package; broad
  `except Exception` sites reduced 52 → 21; ruff ruleset widened
  (I, B, UP, SIM, RUF, BLE001, S110, S112).

## [0.7.2] — 2026-07-09

### Fixed

- A memory-store file with malformed YAML frontmatter no longer crashes
  `ai-memory dream`: consolidation, hash-recalculation, and rewrite-task scans
  skip the bad file and surface a warning instead of aborting.

## [0.7.1] — 2026-07-08

### Fixed

- All 15 findings from the first realistic end-to-end test campaign, notably:
  MCP dream results no longer report `isError` on success (P-13, first fix);
  git hooks pin the absolute CLI path and fail audibly instead of silently
  no-oping on unactivated venvs (P-04); failure-memory dedup survives reworded
  errors; installer prefers local binaries with a pinned-uvx fallback; append
  preserves priority; `verify` clears stale markers; no-op dreams keep the git
  tree clean; UTF-8 CLI output on legacy Windows consoles; accurate provider
  warnings; valid diff headers; deterministic contradiction net.

### Added

- Snapshot retention (`ai-memory clean`), `rollback --list`, doctor-clean init.

## [0.7.0] — 2026-07-07

### Added

- **Passive capture** (Phase 3.1): the post-commit hook records every commit
  as episodic memory (`ai-memory capture`) with zero agent cooperation — pure
  Python, no LLM required.
- **Git-native trust** (Phase 3.5): semantic merge driver
  (`ai-memory init --merge-driver`) — two branches appending different facts
  to the same store file merge with zero conflict markers; self-verifying
  `evidence` citations (`ai-memory verify`); failure memory
  (`write_failure_memory_tool`) with occurrence-counted deduplication.
- Session enforcement primitives: `session-start`, `guard-journal`, capture
  stats in `ai-memory status`.

## [0.6.0] — 2026-07-06

### Changed

- **Store-first memory model** (Phase 2, v0.6 — non-breaking): root maps
  (`architecture.md`, `decisions.md`, …) became generated views over
  `memory-store/` categories, rebuilt by Dreaming; hand edits are folded into
  reviewable store entries, never destroyed. `write_local_memory_tool` is
  deprecated for facts (steering sections excepted). Context assembly
  interleaves store and flat files strictly by priority; steering sections are
  always loaded.

## [0.5.0] — 2026-07-06

### Added

- **`ai-memory install`** — one-command MCP client setup for 9 clients
  (claude-code, claude-desktop, vscode, cursor, windsurf, codex, antigravity,
  gemini-cli, cline), with detection, JSON/TOML merge-not-overwrite writes,
  `--dry-run`, and `--uninstall`.
- Official MCP Registry entry (`io.github.elViRafa/memory-fabric`), VS Code /
  Cursor one-click install badges, MCPB bundle for Claude Desktop.

## [0.4.1] — 2026-07-04

### Fixed

- First release with CI green on all three OSes: platform-conditional locking
  stubs (mypy), path-canonicalization test bugs (Windows 8.3 short names,
  macOS `/var` symlink), stdlib `TypedDict` rejected by pydantic on
  Python 3.11, and a real POSIX TOCTOU race in `locking.py`'s
  unlink-after-unlock pattern.

## [0.4.0] — 2026-07-04

### Added

- PyPI packaging with trusted publishing (OIDC) on tag push; CI matrix
  {ubuntu, windows, macos} × {3.11–3.14}; `storage/_core.py` god module split
  into 12 focused modules.

[Unreleased]: https://github.com/elViRafa/agentic-memory/compare/v1.5.0...HEAD
[1.5.0]: https://github.com/elViRafa/agentic-memory/compare/v1.4.6...v1.5.0
[1.4.1]: https://github.com/elViRafa/agentic-memory/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/elViRafa/agentic-memory/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/elViRafa/agentic-memory/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/elViRafa/agentic-memory/compare/v1.2.0...v1.3.0
[0.8.1]: https://github.com/elViRafa/agentic-memory/compare/v0.7.3...v0.8.1
[0.7.3]: https://github.com/elViRafa/agentic-memory/compare/v0.7.2...v0.7.3
[0.7.2]: https://github.com/elViRafa/agentic-memory/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/elViRafa/agentic-memory/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/elViRafa/agentic-memory/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/elViRafa/agentic-memory/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/elViRafa/agentic-memory/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/elViRafa/agentic-memory/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/elViRafa/agentic-memory/releases/tag/v0.4.0
