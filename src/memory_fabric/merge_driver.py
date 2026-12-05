"""Git merge driver for Memory Fabric files: memory that merges with the code
it describes instead of producing textual conflicts on every timestamp both
branches happened to touch.

Registered via ``ai-memory init --merge-driver`` (writes ``.gitattributes`` +
a *local* git config entry — merge driver commands are per-clone by git's own
design, so this must be re-run after every fresh clone; `.gitattributes`
itself is committed and shared, only the driver command registration is
local). Git then invokes, on every conflicting merge of a matched path::

    <driver-command> <ancestor> <ours> <theirs>

and expects the merged result written into ``<ours>``, exiting 0 for a clean
merge or non-zero (with the file left holding whatever content, typically
conflict markers) otherwise.

Merge strategy, cheapest-safe-outcome first:

1. Identical sides, or only one side changed the body -> take that side.
2. Derived views (``generated: true`` root maps, ``index.md``,
   ``memory-store/index.md``) -> union merge, never a conflict. These files are
   rebuilt from ``memory-store/`` on every Dreaming run, so no textual conflict
   in them is worth a human's attention; the union just keeps them readable
   until the next rebuild. See ``_merge_derived_view`` for why the merged file
   is re-stamped rather than left with stale generation hashes.
3. Both sides purely *appended* to a **non-empty** shared prefix (the
   overwhelmingly common case for memory files: two branches each add new
   facts/journal entries) -> concatenate, deduplicating exact-duplicate lines
   the same way ``write_memory_store``'s append mode already does. The
   non-empty requirement is load-bearing: every string starts with ``""``, so
   an add/add merge (both branches created the file independently, no common
   ancestor) would otherwise take this path with *no* shared prefix at all and
   run whole-file dedup over two unrelated bodies — silently deleting the
   repeated per-record boilerplate that gives record-structured files their
   structure. Those belong in the block merge below.
4. Both sides changed different ``##`` blocks, or appended inside the same one
   (two agents writing separate session entries into the same episodic day
   file, plus an edit to an older entry) -> merge block by block. Record logs
   under ``episodic/commits/`` always take this path, because their unit of
   identity is the record, not the line.
5. Anything else (both sides rewrote the same block) -> defer to
   ``git merge-file`` for git's own standard textual 3-way merge with conflict
   markers. This never makes things worse than not having the driver installed
   at all.

Frontmatter fields we know how to reconcile safely regardless of path:
``tags`` (union), ``priority`` (the more urgent value wins), ``last_updated``
(the later timestamp wins).

``resolve_unmerged`` applies the same resolution to an *in-progress* merge from
the index stages, so a team hitting conflicts can clear them without having
registered the driver beforehand (``ai-memory resolve-conflicts``).
"""

from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from memory_fabric._markdown_merge import resolve_conflict as resolve_conflict
from memory_fabric.clients import resolve_cli_binary
from memory_fabric.contracts import ConflictResolution, MergeDriverStatus
from memory_fabric.paths import project_root

# `.gitattributes` line that points matched paths at this driver, and the local
# git config key that maps the driver name to a command. Both must be present
# for git to actually call us: the first is committed and shared, the second is
# per-clone by git's own design (a repo cannot ship executable merge commands).
GITATTRIBUTES_PATTERN = ".ai-memory/**/*.md merge=memory-fabric"
_ATTRIBUTES_MARKER = "merge=memory-fabric"
_DRIVER_CONFIG_KEY = "merge.memory-fabric.driver"


def _git_merge_file_fallback(ancestor: str, ours: str, theirs: str) -> int:
    """Run git's own textual 3-way merge, writing conflict markers into `ours`
    on failure. Matches default git behavior exactly — the safety net for any
    change shape our semantic merge doesn't understand."""
    try:
        res = subprocess.run(
            ["git", "merge-file", ours, ancestor, theirs],
            capture_output=True,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"ai-memory merge-driver: git merge-file unavailable: {exc}", file=sys.stderr)
        return 1
    return res.returncode


def run(ancestor: str, ours: str, theirs: str, path: str | None = None) -> int:
    """Entry point for `ai-memory merge-driver <ancestor> <ours> <theirs> [path]`.

    `path` is git's `%P` (the real pathname being merged; `ours` is a temp file).
    Optional: clones that registered the driver before `%P` was passed keep
    working, they just lose the path hint.
    """
    ancestor_text = (
        Path(ancestor).read_text(encoding="utf-8", errors="replace")
        if Path(ancestor).exists()
        else ""
    )
    ours_text = Path(ours).read_text(encoding="utf-8", errors="replace")
    theirs_text = (
        Path(theirs).read_text(encoding="utf-8", errors="replace") if Path(theirs).exists() else ""
    )

    merged, warnings = resolve_conflict(ancestor_text, ours_text, theirs_text, path_hint=path)
    label = path or Path(ours).name
    for warning in warnings:
        print(f"ai-memory merge-driver: {label}: {warning}", file=sys.stderr)

    if merged is not None:
        Path(ours).write_text(merged, encoding="utf-8")
        return 0

    return _git_merge_file_fallback(ancestor, ours, theirs)


def _git_output(root: Path, *args: str) -> str | None:
    """Run a read-only git command, returning stdout or None when it fails."""
    try:
        res = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return res.stdout.decode("utf-8", errors="replace")


def resolve_unmerged(cwd: str, memory_only: bool = True) -> ConflictResolution:
    """Resolve the conflicted `.ai-memory` files of an in-progress merge.

    The driver only runs for people who registered it *before* merging. This
    does the same resolution after the fact, reading the three sides from the
    index stages git already recorded (`:1:`/`:2:`/`:3:`), so a team that hit
    conflicts mid-merge can clear them without redoing the merge. Files whose
    conflict needs a human are left untouched and reported.
    """
    root = project_root(cwd)
    resolved: list[str] = []
    deferred: list[str] = []
    warnings: list[str] = []

    if not (root / ".git").exists():
        return {
            "ok": False,
            "resolved": resolved,
            "deferred": deferred,
            "warnings": ["Git repository not found; nothing to resolve."],
        }

    listing = _git_output(root, "diff", "--name-only", "--diff-filter=U", "-z")
    if listing is None:
        return {
            "ok": False,
            "resolved": resolved,
            "deferred": deferred,
            "warnings": ["Could not list unmerged paths; is a merge in progress?"],
        }

    paths = [p for p in listing.split("\0") if p]
    for rel_path in paths:
        if memory_only and not (rel_path.startswith(".ai-memory/") and rel_path.endswith(".md")):
            continue
        # Stage 1 is absent for add/add conflicts — an empty ancestor is exactly
        # the right base there, so a missing stage is not an error.
        ancestor_text = _git_output(root, "show", f":1:{rel_path}") or ""
        ours_text = _git_output(root, "show", f":2:{rel_path}")
        theirs_text = _git_output(root, "show", f":3:{rel_path}")
        if ours_text is None or theirs_text is None:
            deferred.append(rel_path)
            warnings.append(f"{rel_path}: one side is missing (delete/modify); resolve by hand.")
            continue

        merged, file_warnings = resolve_conflict(
            ancestor_text, ours_text, theirs_text, path_hint=rel_path
        )
        warnings.extend(f"{rel_path}: {w}" for w in file_warnings)
        if merged is None:
            deferred.append(rel_path)
            continue

        (root / rel_path).write_text(merged, encoding="utf-8")
        if _git_output(root, "add", "--", rel_path) is None:
            deferred.append(rel_path)
            warnings.append(f"{rel_path}: merged content written but `git add` failed; stage it.")
            continue
        resolved.append(rel_path)

    return {"ok": not deferred, "resolved": resolved, "deferred": deferred, "warnings": warnings}


def merge_driver_status(cwd: str) -> MergeDriverStatus:
    """Report whether this clone will actually run the driver.

    Three things have to hold and they fail independently: `.gitattributes`
    declares the attribute (committed and shared), the clone registers a driver
    command (local, by git's own design), and that command still resolves to
    something executable here. A teammate who clones and merges without the
    second gets plain textual conflicts; a moved venv breaks the third the same
    way, and both are silent — git just writes conflict markers into memory
    files. `active` requires all three.
    """
    root = project_root(cwd)
    gitattributes = root / ".gitattributes"
    declared = False
    if gitattributes.exists():
        try:
            declared = _ATTRIBUTES_MARKER in gitattributes.read_text(
                encoding="utf-8", errors="replace"
            )
        except OSError:
            declared = False
    command = (_git_output(root, "config", "--get", _DRIVER_CONFIG_KEY) or "").strip()
    registered = bool(command)
    command_ok = registered and driver_command_resolves(command)
    return {
        "declared": declared,
        "registered": registered,
        "command": command,
        "command_ok": command_ok,
        "active": declared and registered and command_ok,
    }


def install_merge_driver(cwd: str) -> dict[str, Any]:
    """Wire the merge driver into this clone: `.gitattributes` (shared, committed)
    + local `git config` (per-clone, per git's own design — must be re-run after
    every fresh clone)."""
    root = project_root(cwd)
    git_dir = root / ".git"
    if not (git_dir.exists() and git_dir.is_dir()):
        return {
            "ok": False,
            "gitattributes_changed": False,
            "warnings": ["Git repository not found; merge driver was not installed."],
        }

    gitattributes = root / ".gitattributes"
    existing = gitattributes.read_text(encoding="utf-8") if gitattributes.exists() else ""
    changed_attrs = False
    if _ATTRIBUTES_MARKER not in existing:
        separator = "" if not existing or existing.endswith("\n") else "\n"
        gitattributes.write_text(
            existing + separator + GITATTRIBUTES_PATTERN + "\n", encoding="utf-8"
        )
        changed_attrs = True

    _register_driver_command(root)

    return {
        "ok": True,
        "gitattributes_changed": changed_attrs,
        "warnings": [
            "Merge driver registration is per-clone by git's own design: "
            "commit .gitattributes, but re-run `ai-memory init --merge-driver` "
            "(or have teammates run it) after every fresh clone. `ai-memory "
            "doctor` warns when a clone is missing it."
        ],
    }


def build_driver_command() -> str:
    """The shell command git runs for a matched path.

    Prefer the absolute CLI that ``resolve_cli_binary`` verified can import
    this package, then fall back to PATH. PATH-first used to hide broken
    Scoop/uv shims that share the name ``ai-memory`` but cannot import
    ``memory_fabric`` — git then wrote conflict markers into memory files.
    The absolute path is the install that registered the driver; PATH remains
    as a secondary so a relocated venv can still work when that path is gone.

    %P is the real pathname being merged (%A is a temp file), which is what
    lets the driver recognize index.md as a rebuilt view.
    """
    args = "merge-driver '%O' '%A' '%B' '%P'"
    resolved, _warning = resolve_cli_binary()
    if resolved == "ai-memory":
        # No absolute path to fall back to; PATH is all there is.
        return f"ai-memory {args}"
    quoted = f'"{resolved}"'
    return (
        f"if [ -f {quoted} ]; then {quoted} {args}; "
        f"elif command -v ai-memory >/dev/null 2>&1; then ai-memory {args}; "
        f"else {quoted} {args}; fi"
    )


def driver_command_executables(command: str) -> list[str]:
    """Every executable the registered driver command could invoke.

    `build_driver_command` emits a two-branch shell command, and clones
    registered by older versions hold a single plain command — both reduce to
    "the word in command position", which is what this collects so `doctor` can
    check that at least one of them actually resolves.
    """
    try:
        tokens = shlex.split(command)
    except ValueError:
        return []
    # Words that end a command and start the next one. `shlex` leaves
    # redirections glued to their operand (`>/dev/null`, `2>&1;`), which is
    # fine: those are never in command position.
    separators = {"if", "then", "else", "elif", "do", ";", "&&", "||", "|", "!"}
    terminators = {"fi", "done", "esac"}
    executables: list[str] = []
    expect_command = True
    for token in tokens:
        if token in terminators:
            expect_command = False
        elif token in separators:
            expect_command = True
        elif expect_command:
            executables.append(token)
            expect_command = False
    return executables


def driver_command_resolves(command: str) -> bool:
    """Whether the registered driver command names something git can execute."""
    if not command.strip():
        return False
    for executable in driver_command_executables(command):
        if shutil.which(executable) or Path(executable).exists():
            return True
    return False


def _register_driver_command(root: Path) -> None:
    """Write the per-clone `merge.memory-fabric.*` git config entries."""
    for key, value in (
        ("merge.memory-fabric.name", "Memory Fabric semantic merge"),
        (_DRIVER_CONFIG_KEY, build_driver_command()),
    ):
        subprocess.run(
            ["git", "config", key, value],
            cwd=root,
            check=False,
            capture_output=True,
        )


def ensure_merge_driver_registered(cwd: str) -> bool:
    """Register the driver in this clone if the repo already asks for it.

    Closes the gap that makes memory files conflict on teams: the person who ran
    `init --merge-driver` commits `.gitattributes`, but every teammate's clone
    starts without the local driver command and silently falls back to textual
    merges. Any later `ai-memory init` in such a clone picks it up. A
    registration that no longer *resolves* (moved venv, `.git/config` carried
    over from another machine) is repaired the same way, since it fails just as
    silently. Returns True when a registration was written.
    """
    status = merge_driver_status(cwd)
    if not status["declared"] or (status["registered"] and status["command_ok"]):
        return False
    root = project_root(cwd)
    if not (root / ".git").is_dir():
        return False
    _register_driver_command(root)
    return merge_driver_status(cwd)["command_ok"]
