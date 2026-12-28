"""Typed result contracts for Memory Fabric public APIs.

NOTE: this module must NOT use `from __future__ import annotations`. PEP 563
stringifies annotations, and the TypedDict metaclass cannot see `NotRequired[...]`
inside a string annotation — every key silently lands in `__required_keys__`,
and pydantic (via the `mcp` extra) then rejects tool results that legitimately
omit optional keys (e.g. `DreamResult` without `evaluation`). Classes are
ordered so no forward references are needed; `tests/test_contracts.py` guards
the required/optional key split.
"""

import sys
from typing import Any, Literal

# pydantic (pulled in by the optional `mcp` extra, to build tool schemas from these
# TypedDicts) rejects typing.TypedDict on Python < 3.12 in favor of typing_extensions'
# version. typing_extensions is only guaranteed present when `mcp` is installed (it's a
# transitive pydantic dependency) — core-only installs on 3.11 fall back to stdlib, which
# is fine there since pydantic never touches these types without the `mcp` extra.
if sys.version_info >= (3, 12):
    from typing import NotRequired, TypedDict
else:
    try:
        from typing import NotRequired

        from typing_extensions import TypedDict
    except ImportError:
        from typing import NotRequired, TypedDict


Priority = Literal["high", "medium", "low"]
WriteMode = Literal["append", "replace"]
DreamMode = Literal["light", "deep"]


class InitResult(TypedDict):
    created: bool
    memory_dir: str
    files_created: list[str]
    warnings: list[str]
    # `| None`: see the FastMCP output-validation note on DreamResult.evaluation
    # below. Currently always populated by initialize_memory_fabric_tool, so
    # dormant rather than live — kept nullable so it stays that way.
    resource_uris: NotRequired[list[str] | None]


class PackStats(TypedDict):
    """Closed-vocabulary packer outcome for the field diary. No section slugs."""

    token_budget: int
    estimated_tokens: int
    budget_fit: bool
    startup_mode: str
    index_used: bool
    query_present: bool
    query_len: int
    tokens_by_role: dict[str, int]
    included_by_role: dict[str, int]
    omitted_by_role: dict[str, int]
    included_by_priority: dict[str, int]
    omitted_by_priority: dict[str, int]
    largest_included_tokens: int
    largest_included_role: str | None
    truncated_n: int
    warning_codes: list[str]


RetrievalStatus = Literal["matched", "historical_only", "no_match", "budget_limited"]


class StoreReference(TypedDict):
    cwd: str
    store_path: str


class ContextBundle(TypedDict):
    text: str
    included_sections: list[str]
    omitted_sections: list[str]
    token_budget: int
    estimated_tokens: int
    warnings: list[str]
    pack_stats: NotRequired[PackStats | None]
    store_references: NotRequired[dict[str, StoreReference] | None]
    mandatory_steering_tokens: NotRequired[int | None]
    suggested_retry_budget: NotRequired[int | None]
    retrieval_status: NotRequired[RetrievalStatus | None]


class MemorySection(TypedDict):
    section: str
    path: str
    text: str
    metadata: dict[str, Any]
    truncated: bool
    warnings: list[str]


class SearchResult(TypedDict):
    section: str
    path: str
    line: int
    snippet: str
    cwd: NotRequired[str]
    store_path: NotRequired[str]
    backend: NotRequired[str]  # 'ripgrep' | 'python' — which search backend was used
    score: NotRequired[float]  # BM25 * priority * recency; present after ranking


class WriteResult(TypedDict):
    changed: bool
    path: str
    redactions: int
    warnings: list[str]


class PatchPreview(TypedDict):
    patch: str
    affected_files: list[str]
    redactions: int
    warnings: list[str]


class EpisodicJournalResult(TypedDict):
    """Result returned by write_session_journal_tool."""

    changed: bool
    store_path: str
    path: str
    date: str
    redactions: int
    warnings: list[str]


class RetrievalFixtureWriteResult(TypedDict):
    path: str
    case_count: int
    changed: bool


class StoreWriteResult(TypedDict):
    changed: bool
    path: str
    store_path: str
    redactions: int
    warnings: list[str]


class StoreReadResult(TypedDict):
    store_path: str
    path: str
    text: str
    metadata: dict[str, Any]
    truncated: bool
    warnings: list[str]


class StoreEntry(TypedDict):
    store_path: str
    path: str
    summary: str
    priority: str
    tags: list[str]
    last_updated: str


class StoreListResult(TypedDict):
    entries: list[StoreEntry]
    total: int
    warnings: list[str]


class ReviewEntry(TypedDict):
    store_path: str
    path: str
    title: str
    summary: str
    review_status: str
    preview: str


class ReviewListResult(TypedDict):
    entries: list[ReviewEntry]
    total: int
    warnings: list[str]


class ReviewActionResult(TypedDict):
    changed: bool
    action: str
    store_path: str
    target_store_path: str
    path: str
    warnings: list[str]


class DoctorResult(TypedDict):
    ok: bool
    errors: list[str]
    warnings: list[str]
    checked_files: list[str]
    agents: NotRequired[dict[str, Any]]


class ConflictResolution(TypedDict):
    """Outcome of resolving the conflicted memory files of an in-progress merge.

    `ok` is False when any file was left for a human (`deferred`), so the CLI can
    exit non-zero while still having staged everything it could resolve.
    """

    ok: bool
    resolved: list[str]
    deferred: list[str]
    warnings: list[str]


class MergeDriverStatus(TypedDict):
    """Whether this clone will run the semantic merge driver. `declared` is the
    shared `.gitattributes` half, `registered` the per-clone git config half,
    and `command_ok` says the registered `command` still resolves to something
    executable in this environment (a venv that moved leaves a registration
    pointing at nothing). `active` is true only when all three hold — anything
    less and git silently falls back to a textual merge."""

    declared: bool
    registered: bool
    command: str
    command_ok: bool
    active: bool


class InstallResult(TypedDict):
    client: str
    scope: Literal["global", "project"]
    method: Literal["json-merge", "toml-append", "cli"]
    ok: bool
    changed: bool
    path: str
    diff: str
    backup_path: str
    command: str
    warnings: list[str]


class InstallAllResult(TypedDict):
    results: list[InstallResult]
    warnings: list[str]


class HookInstallResult(TypedDict):
    """Result of wiring memory-fabric into a client's *lifecycle hook*
    mechanism (SessionStart/Stop/PreCompact-style enforcement) — distinct from
    `InstallResult`, which wires the MCP server connection itself. A client
    with no registered hook adapter yet reports `supported: False` rather than
    silently no-op'ing.
    """

    client: str
    ok: bool
    changed: bool
    supported: bool
    path: str
    diff: str
    backup_path: str
    warnings: list[str]


class StatusResult(TypedDict):
    cwd: str
    memory_dir: str
    memory_exists: bool
    global_dir: str
    provider_configured: bool
    local_files: list[str]
    memory_sizes: dict[str, dict[str, int]]
    version: str
    capture: NotRequired[dict[str, Any]]
    snapshots: NotRequired[dict[str, Any]]
    candidates_count: NotRequired[int]
    diary: NotRequired[dict[str, Any]]


DiaryLevel = Literal["counts", "counts+queries"]


class DiaryStatusResult(TypedDict):
    """Local field-diary consent and on-disk state. Never implies a network path."""

    approved: bool
    level: str | None
    approved_at: str | None
    scope: str
    diary_dir: str
    consent_path: str
    events_today: int
    last_pack: str | None
    muted: bool
    kill_switch: bool
    warnings: list[str]


class DiaryActionResult(TypedDict):
    changed: bool
    approved: bool
    level: str | None
    path: str
    message: str
    warnings: list[str]


# ``from`` is a keyword, so the pack result uses the functional TypedDict form.
DiaryPackResult = TypedDict(
    "DiaryPackResult",
    {
        "path": str,
        "event_n": int,
        "project_n": int,
        "queries_included": bool,
        "from": str | None,
        "to": str | None,
        "warnings": list[str],
        "message": str,
    },
)


class DiaryAnalyzeResult(TypedDict):
    """Maintainer analyze report over a pack or local diary. Exit code uses ``ok``."""

    ok: bool
    source: str
    event_n: int
    project_n: int
    projects: dict[str, Any]
    rollup: dict[str, Any]
    warnings: list[str]
    message: str


class DiaryPruneResult(TypedDict):
    """Preview of plausible ephemeral projects or results of a targeted prune."""

    ok: bool
    candidates: dict[str, int]
    removed_events: int
    warnings: list[str]


class MapsRegenResult(TypedDict):
    """Result of regenerating root map sections from the memory-store tree."""

    maps_written: list[str]
    legacy_folded: list[str]
    warnings: list[str]


class MigrateEntryPlan(TypedDict):
    """One store entry a migration will create from a legacy section chunk."""

    store_path: str
    title: str
    # Where the chunk came from: the H2 heading text, or "(preamble)".
    source: str
    chars: int
    # "planned" (dry-run) | "written" | "already-migrated" (identical entry
    # found on disk — makes re-runs after a partial failure resumable).
    status: str


class MigrateSectionPlan(TypedDict):
    """Migration plan for one legacy hand-written section."""

    section: str
    category: str
    # True when an LLM proposed the entry names/tags; content is always the
    # verbatim heuristic chunks either way.
    llm_named: bool
    entries: list[MigrateEntryPlan]


class MigrateResult(TypedDict):
    """Result of `ai-memory migrate` (store-first migration, ROADMAP Phase 2.2).

    Deliberately total (no NotRequired): this ships CLI-only, but if it ever
    becomes an MCP tool the FastMCP omitted-optional-becomes-null trap
    (see DreamResult.evaluation) can't apply to an all-required contract.
    """

    changed: bool
    dry_run: bool
    snapshot: str | None
    sections_migrated: list[str]
    entries_written: list[str]
    maps_written: list[str]
    plan: list[MigrateSectionPlan]
    redactions: int
    warnings: list[str]


class DreamConsolidation(TypedDict):
    duplicates_found: int
    lines_removed: int
    files_touched: list[str]
    warnings: NotRequired[list[str]]


class DreamRewriteTask(TypedDict):
    section: str
    reason: str
    instruction: str


class EvalCheck(TypedDict):
    id: str
    status: Literal["pass", "warn", "fail"]
    severity: Literal["info", "low", "medium", "high"]
    message: str
    recommendation: str
    command: NotRequired[str]


class EvidenceCounts(TypedDict):
    resolved: int
    broken: int
    skipped: int
    untested: int


class RetrievalCoverage(TypedDict):
    status: Literal["pass", "fail", "untested"]
    passed: int
    failed: int


class EvalCoverage(TypedDict):
    evidence: EvidenceCounts
    retrieval: RetrievalCoverage


class EvalCategory(TypedDict):
    evidence_counts: NotRequired[EvidenceCounts]
    name: str
    score: int
    status: Literal["pass", "warn", "fail"]
    weight: int
    checks: list[EvalCheck]


class EvalResult(TypedDict):
    kind: Literal["memory"]
    blocking_reasons: list[EvalCheck]
    advisories: list[EvalCheck]
    coverage: EvalCoverage
    generated_at: str
    cwd: str
    memory_dir: str
    score: int
    status: Literal["pass", "warn", "fail"]
    categories: list[EvalCategory]
    recommendations: list[str]
    report_paths: list[str]
    warnings: list[str]
    llm_notes: list[str]


class BenchSearchScore(TypedDict):
    hit_count: int
    first_correct_rank: int | None
    recall_at_5: float | None
    passed: bool


class BenchContextScore(TypedDict):
    evidence_fragments: int
    matched_store_paths: list[str]
    phrase_hit: bool
    metadata_only_sections: list[str]
    text_only_sections: list[str]
    passed: bool
    retrieval_status: NotRequired[RetrievalStatus | None]


class BenchTaskScore(TypedDict):
    id: str
    query: str
    expected_store_paths: list[str]
    memory_on_hits: list[str]
    memory_off_hits: list[str]
    memory_on_recall: float
    memory_off_recall: float
    memory_on_token_hit: bool
    memory_off_token_hit: bool
    expected_tokens: list[str]
    expected_status: str | None
    search_expected_store_paths: list[str]
    search: dict[Literal["memory_on", "memory_off"], BenchSearchScore]
    task_context: dict[Literal["memory_on", "memory_off"], BenchContextScore]
    passed: bool


class BenchResult(TypedDict):
    kind: Literal["coding-memory"]
    engine_version: str
    generated_at: str
    fixture: str
    k: int
    tasks: list[BenchTaskScore]
    memory_on_recall: float
    memory_off_recall: float
    lift: float
    passed: bool
    warnings: list[str]
    report_markdown: str


class DreamEvalResult(TypedDict):
    kind: Literal["dream"]
    generated_at: str
    cwd: str
    memory_dir: str
    baseline_snapshot: str
    before_score: int
    after_score: int
    delta: int
    score: int
    status: Literal["pass", "warn", "fail"]
    changed_files: list[str]
    improvements: list[str]
    regressions: list[str]
    categories: list[EvalCategory]
    recommendations: list[str]
    report_paths: list[str]
    warnings: list[str]
    llm_notes: list[str]


class DreamResult(TypedDict):
    changed: bool
    snapshot: str | None
    warnings: list[str]
    checked_files: list[str]
    candidate_store: str
    patch_preview: str
    affected_files: list[str]
    consolidation: DreamConsolidation
    rewrite_tasks: list[DreamRewriteTask]
    apply_required: bool
    redactions: int
    # `| None`, not just NotRequired[DreamEvalResult]: FastMCP converts a
    # tool's top-level return TypedDict into a BaseModel by giving every
    # NotRequired field `default=None` while leaving its original (non-null)
    # annotation in place (`_create_model_from_typeddict`), then dumps the
    # result without `exclude_unset`. An omitted `evaluation` therefore
    # serializes onto the wire as an explicit `null`, which a non-nullable
    # `object` schema rejects — resurfacing P-13 (isError: True on a
    # successful apply) through the real MCP path even though direct
    # TypeAdapter validation (tests/test_contracts.py) looks clean. Found via
    # tests/test_mcp_contract.py, which calls tools through an in-process
    # ClientSession instead of the raw Python function.
    evaluation: NotRequired[DreamEvalResult | None]
