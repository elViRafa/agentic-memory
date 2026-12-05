"""End-to-end git hook test: a real `git commit`, not just hook-file content.

test_memory_fabric.py's `test_init_install_hooks_creates_post_commit_hook` and
`test_init_install_hooks_is_idempotent` only assert what the generated hook
*file* contains, against a fake `.git/` directory (`git_dir.mkdir()` — never a
real repo, so no hook ever actually runs). That was the gap behind P-04: hooks
that read perfectly correct but silently no-op in a real commit because the
resolved `ai-memory` binary isn't on PATH in the shell git spawns. This file
closes that gap by running a real `git init` + `git commit` and checking the
hook's actual side effect (an episodic capture record) landed on disk.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

from memory_fabric.cli import main
from memory_fabric.client_hooks import install_hooks
from memory_fabric.clients import resolve_cli_binary
from memory_fabric.hook_runner import run_cursor_hook
from memory_fabric.merge_driver import GITATTRIBUTES_PATTERN
from memory_fabric.storage import (
    initialize_memory_fabric,
    write_memory_store,
    write_session_journal,
)
from memory_fabric.storage.upgrade import upgrade_workspaces

HAS_GIT = shutil.which("git") is not None


def _run_git(cwd: str, *args: str, timeout: float = 60.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


@unittest.skipUnless(HAS_GIT, "git is not available on PATH")
class HookEndToEndTests(unittest.TestCase):
    def test_real_commit_triggers_passive_capture(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            init = _run_git(temp, "init")
            self.assertEqual(init.returncode, 0, init.stderr)
            _run_git(temp, "config", "user.email", "test@example.invalid")
            _run_git(temp, "config", "user.name", "Memory Fabric Test")

            initialize_memory_fabric(temp, install_hooks=True)
            post_commit = Path(temp) / ".git" / "hooks" / "post-commit"
            self.assertTrue(post_commit.exists())

            (Path(temp) / "README.md").write_text("# Test project\n", encoding="utf-8")
            add = _run_git(temp, "add", "README.md")
            self.assertEqual(add.returncode, 0, add.stderr)

            commit = _run_git(temp, "commit", "-m", "Initial commit for hook e2e test")
            self.assertEqual(commit.returncode, 0, commit.stderr)

            # P-04 regression: a hook that can't find its CLI must say so loudly,
            # not disappear behind `|| true`. It must never appear on a machine
            # where the hook resolved correctly, which this one did (it's the
            # same interpreter's sibling binary that ran this test).
            hook_output = commit.stdout + commit.stderr
            self.assertNotIn("command not found", hook_output)
            self.assertNotIn("hook skipped", hook_output)

            full_hash = _run_git(temp, "rev-parse", "HEAD").stdout.strip()
            self.assertTrue(full_hash)

            # The capture file is named after the commit's *author date* in the
            # committer's local timezone (capture.py takes author_date[:10]) —
            # not after UTC "today". Asserting datetime.now(UTC) here made this
            # test fail every day from 20:00 to midnight in UTC-4: the two
            # clocks disagree on the date for exactly the offset window. Derive
            # the expected name from the same source capture itself uses.
            author_date = _run_git(temp, "show", "-s", "--format=%aI", "HEAD").stdout.strip()
            self.assertGreaterEqual(len(author_date), 10, author_date)
            episodic_path = (
                Path(temp)
                / ".ai-memory"
                / "memory-store"
                / "episodic"
                / "commits"
                / author_date[:10]
                / f"{full_hash[:10]}.md"
            )
            self.assertTrue(
                episodic_path.exists(),
                f"post-commit hook did not produce an episodic capture record; "
                f"hook output was:\n{hook_output}",
            )
            content = episodic_path.read_text(encoding="utf-8")
            self.assertIn(full_hash[:10], content)
            self.assertIn("Initial commit for hook e2e test", content)


def _hook_shells() -> list[tuple[str, list[str]]]:
    if os.name != "nt":
        return [("sh", ["/bin/sh", "-c"])]
    shells = [
        ("cmd", ["cmd.exe", "/d", "/s", "/c"]),
        ("powershell", ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]),
    ]
    if git := shutil.which("git"):
        shell = Path(git).resolve().parent.parent / "bin" / "sh.exe"
        if shell.is_file():
            shells.append(("sh", [str(shell), "-c"]))
    return shells


@pytest.mark.parametrize(("name", "shell"), _hook_shells())
def test_generated_cursor_hooks_forward_stdin_and_exit(
    tmp_path: Path, name: str, shell: list[str]
) -> None:
    root = tmp_path / "project with spaces"
    root.mkdir()
    initialize_memory_fabric(str(root))
    executable, warning = resolve_cli_binary()
    assert warning is None
    launcher = tmp_path / (
        "launcher with spaces.exe" if os.name == "nt" else "launcher with spaces"
    )
    shutil.copy2(executable, launcher)
    with mock.patch(
        "memory_fabric._cursor_hooks.resolve_cli_binary", return_value=(str(launcher), None)
    ):
        assert install_hooks(str(root), "cursor")["changed"]
    hooks = json.loads((root / ".cursor" / "hooks.json").read_text(encoding="utf-8"))["hooks"]

    def run(event: str, payload: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        command = hooks[event][0]["command"]
        if name == "powershell":
            command += "\nexit $LASTEXITCODE"
        return subprocess.run(
            [*shell, command],
            input=json.dumps(payload or {}),
            cwd=root,
            capture_output=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )

    started = run("sessionStart")
    assert started.returncode == 0, started.stderr
    assert "read_combined_context_tool" in json.loads(started.stdout)["additional_context"]
    denied = run("beforeReadFile", {"file_path": ".ai-memory/index.md"})
    assert denied.returncode == 2, denied.stderr
    assert json.loads(denied.stdout)["permission"] == "deny"
    stopped = run("stop")
    assert stopped.returncode == 2 and "write_session_journal_tool" in stopped.stderr
    write_session_journal(str(root), "Verified the generated Cursor hook.")
    assert run("stop").returncode == 0
    compacted = run("preCompact")
    assert compacted.returncode == 0
    assert json.loads(compacted.stdout) == {}
    launcher.unlink()
    if os.name == "nt":
        assert run("stop").returncode == 0


def test_cursor_hook_dream_failure_still_checks_journal(tmp_path: Path, capsys) -> None:
    with (
        mock.patch("memory_fabric.hook_runner.store_index_is_stale", return_value=True),
        mock.patch("memory_fabric.hook_runner.dream", side_effect=OSError("cold cache")),
        mock.patch(
            "memory_fabric.hook_runner.guard_journal",
            return_value={"ok": False, "reason": "journal is missing"},
        ),
    ):
        assert run_cursor_hook(str(tmp_path), "cursor-stop") == 2
    assert "journal is missing" in capsys.readouterr().err

    with mock.patch("memory_fabric.hook_runner.guard_journal", side_effect=OSError("bad marker")):
        assert run_cursor_hook(str(tmp_path), "cursor-stop") == 0
    assert json.loads(capsys.readouterr().out) == {}


@pytest.mark.skipif(not HAS_GIT, reason="git is not available")
def test_upgrade_repairs_legacy_hooks_and_is_repeatable(tmp_path: Path) -> None:
    root = tmp_path / "initialized"
    root.mkdir()
    (tmp_path / "uninitialized").mkdir()
    assert _run_git(str(root), "init").returncode == 0
    initialize_memory_fabric(str(root), install_hooks=True)
    hooks = root / ".git" / "hooks"
    legacy = (
        "#!/bin/sh\n# Memory Fabric post-commit hook\n"
        "python -m memory_fabric.cli dream --mode light --apply || true\n"
        "echo 'custom post-commit'\n"
    )
    post = hooks / "post-commit"
    post.write_text(legacy, encoding="utf-8")
    pre = hooks / "pre-commit"
    pre_current = pre.read_text(encoding="utf-8")
    pre.write_text(
        pre_current.replace(
            next(
                line for line in pre_current.splitlines() if line.startswith("MEMORY_FABRIC_BIN=")
            ),
            'MEMORY_FABRIC_BIN="C:/Python314/Scripts/ai-memory.EXE"',
        ),
        encoding="utf-8",
    )
    attrs = root / ".gitattributes"
    attrs.write_text(GITATTRIBUTES_PATTERN, encoding="utf-8")
    cursor_path = root / ".cursor" / "hooks.json"
    custom_a = {"command": "echo custom a", "timeout": 10}
    custom_b = {"command": "echo custom b"}
    cursor_path.write_text(
        json.dumps(
            {
                "version": 1,
                "hooks": {
                    "stop": [
                        custom_a,
                        {"command": "old.exe guard-journal # memory-fabric-managed"},
                        custom_b,
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    write_memory_store(str(root), "architecture/upgrade", "A new note needs an index row.")
    report = asyncio.run(upgrade_workspaces(str(root), scan_dir=str(tmp_path), dry_run=True))
    assert report["ok"]
    assert len(report["workspaces"]) == 1
    assert set(report["workspaces"][0]["actions"]) == {
        "git_hooks",
        "cursor_hooks",
        "merge_driver",
        "light_dream",
    }
    assert post.read_text(encoding="utf-8") == legacy
    assert _run_git(str(root), "config", "--get", "merge.memory-fabric.driver").returncode != 0
    assert main(["--cwd", str(root), "upgrade-workspace"]) == 0
    assert "custom post-commit" in post.read_text(encoding="utf-8")
    assert " dream " not in post.read_text(encoding="utf-8")
    assert "Python314" not in pre.read_text(encoding="utf-8")
    assert _run_git(str(root), "config", "--get", "merge.memory-fabric.driver").returncode == 0
    managed = json.loads(cursor_path.read_text(encoding="utf-8"))["hooks"]["stop"]
    assert managed[::2] == [custom_a, custom_b]
    again = asyncio.run(upgrade_workspaces(str(root)))
    assert again["ok"]
    assert again["workspaces"][0]["actions"] == {}
    assert install_hooks(str(root), "cursor", uninstall=True)["changed"]
    assert json.loads(cursor_path.read_text(encoding="utf-8"))["hooks"]["stop"] == [
        custom_a,
        custom_b,
    ]


if __name__ == "__main__":
    unittest.main()
