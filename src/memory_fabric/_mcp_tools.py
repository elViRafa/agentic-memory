"""MCP handlers for workspace memory and recall."""

from __future__ import annotations

import os
import urllib.parse

from memory_fabric._mcp_sdk import Context
from memory_fabric.contracts import (
    ContextBundle,
    EpisodicJournalResult,
    InitResult,
    MemorySection,
    PatchPreview,
    RetrievalFixtureWriteResult,
    ReviewActionResult,
    ReviewListResult,
    SearchResult,
    StoreListResult,
    StoreReadResult,
    StoreWriteResult,
    WriteResult,
)
from memory_fabric.diary.instrument import wrap_mcp_tool
from memory_fabric.llm import load_env_from_cwd
from memory_fabric.paths import validate_cwd
from memory_fabric.storage import (
    delete_memory_store,
    flat_write_rejection,
    initialize_memory_fabric,
    keyword_search,
    list_memory_store,
    propose_memory_patch,
    read_combined_context,
    read_memory_store,
    read_section,
    write_failure_memory,
    write_local_memory,
    write_memory_store,
    write_session_journal,
)
from memory_fabric.storage.retrieve import context_for_task
from memory_fabric.storage.review import drop_review, list_pending_reviews, promote_review

_context_resource_served: set[str] = set()


def _safe_cwd(cwd: str) -> str:
    """Validate the agent-supplied cwd and load .env before any tool call.

    Raises ValueError if cwd is empty, non-existent, or resolves to a
    dangerous system path (path traversal protection).
    """
    safe = validate_cwd(cwd)
    load_env_from_cwd(str(safe))
    return str(safe)


@wrap_mcp_tool("initialize_memory_fabric_tool")
def initialize_memory_fabric_tool(
    cwd: str, memory_prompt: str | None = None, context: Context | None = None
) -> InitResult:
    """Bootstrap Memory Fabric in the project at *cwd*.

    Creates the local `.ai-memory/` directory with starter section files
    (architecture, decisions, debt, etc.), the semantic `memory-store/`
    directory, a `.gitignore`, and deploys agent instruction files for all
    supported platforms (GitHub Copilot, Claude Code, Gemini CLI, etc.).
    Safe to call multiple times — missing files are created, and existing content is preserved (some files may be appended or updated).

    Also returns ``resource_uris`` with the MCP Resource URIs for this project.
    Clients that support MCP Resources can auto-fetch context from those URIs
    at session start without any explicit tool call.

    Args:
        cwd:           Absolute path to the project root.
        memory_prompt: Optional plain-text prompt to persist as
                       `memory_prompt.txt`, which agents prepend to every
                       context load.  Pass an empty string to delete an
                       existing prompt file.
    """
    safe = _safe_cwd(cwd)
    result = initialize_memory_fabric(safe, memory_prompt=memory_prompt)
    encoded = urllib.parse.quote(safe, safe="")
    result["resource_uris"] = [
        f"memory-fabric://context/{encoded}",
        f"memory-fabric://index/{encoded}",
    ]
    return result


@wrap_mcp_tool("read_combined_context_tool")
def read_combined_context_tool(
    cwd: str,
    max_tokens: int | None = None,
    query: str | None = None,
    context: Context | None = None,
) -> ContextBundle:
    """Load project steering and memory within the token budget.

    On Turn 1, pass the known task as ``query``. With no query, the default
    pack contains steering and startup maps. If relevant files are known,
    call ``context_for_task_tool`` with the query and ``files_open``.

    Args:
        cwd:        Absolute path to the project root.
        max_tokens: Token budget for context assembly.  Defaults to the
                    ``MEMORY_FABRIC_TOKEN_BUDGET`` env var, or 4000 if
                    not set.
        query:      Optional natural-language query.  When provided,
                    sections are ranked by BM25-style keyword relevance so
                    the most relevant content is included first.  Bypasses
                    the result cache.
    """
    safe = _safe_cwd(cwd)
    skip = (os.environ.get("MEMORY_FABRIC_SKIP_STARTUP_DUMP") or "").strip().lower()
    delivered = skip not in {"0", "false", "no"} and safe in _context_resource_served
    return read_combined_context(
        safe, max_tokens=max_tokens, query=query, startup_delivered=delivered
    )


@wrap_mcp_tool("read_section_tool")
def read_section_tool(
    cwd: str, section: str, max_tokens: int = 8000, context: Context | None = None
) -> MemorySection:
    """Read a single flat memory section file by name.

    Flat sections live directly inside `.ai-memory/` (e.g. `architecture`,
    `decisions`, `debt`).  Use ``read_memory_store_tool`` instead for
    semantic store files under `memory-store/`.

    Args:
        cwd:        Absolute path to the project root.
        section:    Section name without the `.md` extension
                    (e.g. ``"architecture"``).
        max_tokens: Maximum tokens to return.  If the file exceeds this
                    limit only its frontmatter summary is returned.
    """
    safe = _safe_cwd(cwd)
    return read_section(safe, section=section, max_tokens=max_tokens)


@wrap_mcp_tool("keyword_search_tool")
def keyword_search_tool(
    cwd: str,
    query: str,
    max_results: int = 10,
    include_related: bool = False,
    context: Context | None = None,
) -> list[SearchResult]:
    """Search all memory files by keyword and return ranked results.

    Uses the local index when available, then ripgrep or a pure-Python scan.
    Granular results include cwd and store_path for read_memory_store_tool.
    Each result contains a ``backend`` field indicating the search engine
    used (``"index"``, ``"ripgrep"`` or ``"python"``).

    Args:
        cwd:         Absolute path to the project root.
        query:       Keyword or phrase to search for.
        max_results: Maximum number of results to return (default 10).
        include_related: Include labeled results from configured linked repositories.
    """
    safe = _safe_cwd(cwd)
    return keyword_search(
        safe, query=query, max_results=max_results, include_related=include_related
    )


@wrap_mcp_tool("context_for_task_tool")
def context_for_task_tool(
    cwd: str,
    query: str,
    files_open: str = "",
    max_tokens: int | None = None,
    include_related: bool = False,
    context: Context | None = None,
) -> ContextBundle:
    """Return steering, relevant passages, and a retrieval status for the task.

    Pass a store_references value directly to read_memory_store_tool. For
    budget_limited, retry with suggested_retry_budget as max_tokens for the
    first eligible passage. A match can include other or historical leads.
    Check the intended reference and the passage itself before relying on it.

    Use this on Turn 1 when relevant files are known and for later task recall.
    Open files help surface failures and decisions that cite them.

    Args:
        cwd:        Absolute path to the project root.
        query:      Natural-language task query. An empty string allows file-only recall.
        files_open: Optional comma-separated open file paths.
        max_tokens: Optional budget override.
        include_related: Include labeled passages from configured linked repositories.
    """
    safe = _safe_cwd(cwd)
    files = [f.strip() for f in files_open.split(",") if f.strip()]
    return context_for_task(
        safe,
        query=query,
        files_open=files or None,
        max_tokens=max_tokens,
        include_related=include_related,
    )


@wrap_mcp_tool("read_global_memory_tool")
def read_global_memory_tool(context: Context | None = None) -> MemorySection:
    """Read the user's Tier 0 directives from the global Memory Fabric directory."""
    from memory_fabric.storage.global_memory import read_global_memory

    return read_global_memory()


@wrap_mcp_tool("list_pending_reviews_tool")
def list_pending_reviews_tool(cwd: str, context: Context | None = None) -> ReviewListResult:
    """List ``review_status: pending`` / ``needs-review`` captures waiting to be promoted."""
    return list_pending_reviews(_safe_cwd(cwd))


@wrap_mcp_tool("promote_review_tool")
def promote_review_tool(
    cwd: str,
    store_path: str,
    target_store_path: str,
    context: Context | None = None,
) -> ReviewActionResult:
    """Promote a pending capture into architecture/, decisions/, or failures/."""
    return promote_review(_safe_cwd(cwd), store_path, target_store_path)


@wrap_mcp_tool("drop_review_tool")
def drop_review_tool(
    cwd: str, store_path: str, context: Context | None = None
) -> ReviewActionResult:
    """Drop a pending capture from the review queue (marks it dropped)."""
    return drop_review(_safe_cwd(cwd), store_path)


@wrap_mcp_tool("write_local_memory_tool")
def write_local_memory_tool(
    cwd: str,
    section: str,
    content: str,
    mode: str = "append",
    context: Context | None = None,
) -> WriteResult:
    """Write or append content to a flat steering/directive section file.

    **Store-first (v1.0):** this tool now writes only the hand-curated
    steering sections (``framework-rules``, ``ubiquitous-language``, or any
    content that declares ``role: steering``), which are always loaded into
    context.  The root map sections (``index``, ``architecture``,
    ``decisions``, ``debt``, ``schemas``) are generated views over
    ``memory-store/`` and are rebuilt by Dreaming — a write to one of them is
    rejected with a pointer to ``write_memory_store_tool``.  Write facts with
    ``write_memory_store_tool`` and run ``dream_tool`` to refresh the maps.

    Duplicate lines are automatically filtered out when appending.
    Secrets detected in ``content`` are redacted before writing.

    Args:
        cwd:     Absolute path to the project root.
        section: Target steering section without `.md` (e.g. ``"framework-rules"``).
        content: Markdown content to write.
        mode:    ``"append"`` (default) adds content after existing text;
                 ``"replace"`` overwrites the section body entirely.
    """
    safe = _safe_cwd(cwd)
    rejection = flat_write_rejection(safe, section=section, content=content)
    if rejection:
        raise ValueError(rejection)
    return write_local_memory(safe, section=section, content=content, mode=mode)  # type: ignore[arg-type]


@wrap_mcp_tool("propose_memory_patch_tool")
def propose_memory_patch_tool(
    cwd: str, instructions: str, context: Context | None = None
) -> PatchPreview:
    """Preview a proposed memory update as a unified diff without writing to disk.

    Parses ``instructions`` to determine the target section or store path,
    applies the change in-memory, and returns a diff so it can be reviewed
    before committing.  The instructions string should begin with exactly
    one of the following mutually exclusive directive lines::

        section: <section_name>   # targets a flat .ai-memory/ section
        store: <store/path>       # targets a memory-store/ semantic path

    Followed by the proposed content.  If no directive is found the content
    is treated as an append to ``index.md``.

    Args:
        cwd:          Absolute path to the project root.
        instructions: Directive + content describing the proposed change.
    """
    safe = _safe_cwd(cwd)
    return propose_memory_patch(safe, instructions=instructions)


@wrap_mcp_tool("write_memory_store_tool")
def write_memory_store_tool(
    cwd: str,
    store_path: str,
    content: str,
    title: str = "",
    tags: str = "",
    priority: str = "",
    mode: str = "replace",
    evidence: str = "",
    supersedes: str = "",
    close_kind: str = "update",
    context: Context | None = None,
) -> StoreWriteResult:
    """Write a memory file to a semantic store path (e.g. 'architecture/decisions/auth-service').

    Args:
        priority: ``high``/``medium``/``low``. Leave empty to keep the
                  existing file's priority (new files default to medium) —
                  inherited high on a completion or episodic note drops to medium.
        evidence: Optional comma-separated citation refs this memory depends
                  on, e.g. ``"src/auth.py:42,commit:abc1234"``. When set,
                  `ai-memory verify` (or the eval's metadata_quality check)
                  flags this memory if the cited file/line/commit stops
                  existing — catching rot automatically instead of relying
                  on a human to notice a stale citation.
        supersedes: Optional comma-separated store paths this write closes.
                    Also accepted as a leading ``supersedes: path`` line in
                    content. Only closes when this writer is at least as
                    entrenched as the target.
        close_kind: ``update`` (world changed) or ``revision`` (earlier
                    record was wrong).
    """
    safe = _safe_cwd(cwd)
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
    evidence_list = [e.strip() for e in evidence.split(",") if e.strip()] if evidence else None
    if evidence_list == []:
        raise ValueError("Provide citation references or use explicit evidence: [] in frontmatter.")
    supersedes_list = (
        [s.strip() for s in supersedes.split(",") if s.strip()] if supersedes else None
    )
    return write_memory_store(
        safe,
        store_path=store_path,
        content=content,
        title=title,
        tags=tag_list,
        priority=priority or None,
        mode=mode,  # type: ignore[arg-type]
        evidence=evidence_list,
        supersedes=supersedes_list,
        close_kind=close_kind or "update",
    )


@wrap_mcp_tool("read_memory_store_tool")
def read_memory_store_tool(
    cwd: str,
    store_path: str,
    max_tokens: int = 8000,
    context: Context | None = None,
    retry_from: str | None = None,
) -> StoreReadResult:
    """Read the exact cwd and store_path from a search hit or task store_references.

    On memory_store_not_found, explicitly choose a suggestion as store_path and
    pass the original reference as retry_from in the same project.
    """
    safe = _safe_cwd(cwd)
    return read_memory_store(
        safe, store_path=store_path, max_tokens=max_tokens, retry_from=retry_from
    )


@wrap_mcp_tool("list_memory_store_tool")
def list_memory_store_tool(
    cwd: str,
    prefix: str = "",
    tags: str = "",
    max_results: int = 50,
    context: Context | None = None,
) -> StoreListResult:
    """List files in the memory store, optionally filtered by prefix and/or tags."""
    safe = _safe_cwd(cwd)
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
    return list_memory_store(safe, prefix=prefix, tags=tag_list, max_results=max_results)


@wrap_mcp_tool("delete_memory_store_tool")
def delete_memory_store_tool(
    cwd: str,
    store_path: str,
    context: Context | None = None,
) -> WriteResult:
    """Remove a memory-store file by its semantic path."""
    safe = _safe_cwd(cwd)
    return delete_memory_store(safe, store_path=store_path)


@wrap_mcp_tool("write_retrieval_fixture_tool")
def write_retrieval_fixture_tool(
    cwd: str, content: str, context: Context | None = None
) -> RetrievalFixtureWriteResult:
    """Validate and write the default YAML retrieval cases for the workspace."""
    from memory_fabric.eval._fixture_writer import write_retrieval_fixture

    return write_retrieval_fixture(_safe_cwd(cwd), content)


@wrap_mcp_tool("write_session_journal_tool")
def write_session_journal_tool(
    cwd: str,
    summary: str,
    key_decisions: list[str] | None = None,
    files_changed: list[str] | None = None,
    session_label: str | None = None,
    context: Context | None = None,
) -> EpisodicJournalResult:
    """Append a timestamped session journal to the episodic memory store.

    Creates or appends to an `episodic/YYYY-MM-DD` store entry that records
    what was accomplished this session. Multiple calls on the same day accumulate
    into a single dated journal file. Journals are history (omitted from
    current-constraint packs). Deep dream folds episodic/commits/ after
    14 days; session journals are not auto-folded at 7 days.
    into monthly summaries.

    Args:
        summary:        2-4 sentence description of what was done this session.
        key_decisions:  Optional list of architecture decisions or choices made.
        files_changed:  Optional list of files created or significantly modified.
        session_label:  Optional short label (e.g. 'auth-refactor'). Defaults to HH:MM UTC.
    """
    safe = _safe_cwd(cwd)
    return write_session_journal(
        safe,
        summary=summary,
        key_decisions=key_decisions,
        files_changed=files_changed,
        session_label=session_label,
    )


@wrap_mcp_tool("write_failure_memory_tool")
def write_failure_memory_tool(
    cwd: str,
    error_summary: str,
    fix_summary: str,
    tags: str = "",
    context: Context | None = None,
) -> WriteResult:
    """Record an error -> fix pair. Call this immediately after fixing a bug.

    The error text is normalized (paths and line numbers stripped) into a
    stable signature, so a repeat of the *same kind* of error accumulates
    onto the same store entry (with a rising `occurrences` count) instead
    of scattering into near-duplicate files. This is the single
    highest-value memory category for a coding agent — "I hit this exact
    error before, here's what fixed it" — searchable via
    `keyword_search_tool` on the next occurrence.

    Args:
        error_summary: The error message or symptom observed.
        fix_summary:   What actually fixed it.
        tags:          Optional comma-separated extra tags.
    """
    safe = _safe_cwd(cwd)
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
    return write_failure_memory(
        safe, error_summary=error_summary, fix_summary=fix_summary, tags=tag_list
    )
