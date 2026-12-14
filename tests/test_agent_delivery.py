"""Integration checks for hybrid delivery. All projects and Git indexes are temporary."""

import json
import os
import shutil
import subprocess
import zipfile

import pytest

from memory_fabric.cli import main
from memory_fabric.storage import agent_transaction as transaction
from memory_fabric.storage import doctor, initialize_memory_fabric, sync_agent_rules
from memory_fabric.templates import DIRECTIVES_BLOCK_START, GRACEFUL_DEGRADATION_RULE

OVERRIDES = {"claude": "import", "cursor": "native"}
CURSOR = ".cursor/rules/memory-fabric.mdc"


def snapshot(root):
    files = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if path.is_file() and ".git" not in relative.parts and "private" not in relative.parts:
            files[relative.as_posix()] = path.read_bytes()
    return files


@pytest.fixture
def legacy(tmp_path):
    (tmp_path / ".ai-memory").mkdir()
    initialize_memory_fabric(str(tmp_path))
    assert sync_agent_rules(str(tmp_path), check=True)["layout"] == "legacy"
    return tmp_path


def test_fresh_hybrid_delivery_and_reinit(tmp_path):
    # macOS temporary projects can sit below the system's /private directory.
    tmp_path = tmp_path / "private" / "project"
    tmp_path.mkdir(parents=True)
    cwd = str(tmp_path)
    initialize_memory_fabric(cwd)
    first = snapshot(tmp_path)
    assert b"@AGENTS.md" in first["GEMINI.md"]
    assert b"split-tool" in first["AGENTS.md"]
    assert b"prepare_dream_payload_tool" in first[".agents/rules/dreaming.md"]
    assert initialize_memory_fabric(cwd)["files_created"] == []
    assert first == snapshot(tmp_path)
    assert sync_agent_rules(cwd, check=True)["success"]


def test_preview_review_migration_and_rollback(legacy):
    cwd = str(legacy)
    config = legacy / ".ai-memory/config.toml"
    config.write_bytes(
        b'# keep\r\nrelated_repos = []\r\n[agents] # local\r\nlayout = "legacy" # retain\r\n'
    )
    root = legacy / "AGENTS.md"
    root.write_bytes(b"Team notes\r\n" + root.read_bytes())
    claude = legacy / "CLAUDE.md"
    claude.write_bytes(
        "Olá\r\n".encode() + claude.read_bytes().replace(b"\n", b"\r\n") + b"\r\nEnd"
    )
    before = snapshot(legacy)
    args = dict(layout="hybrid", delivery=OVERRIDES)
    preview = sync_agent_rules(cwd, check=True, **args)
    assert not preview["success"] and "accept-shared-content" in str(preview["warnings"])
    assert not sync_agent_rules(cwd, **args)["success"]
    assert before == snapshot(legacy)
    result = sync_agent_rules(cwd, accept_shared_content=True, **args)
    assert result["success"], result
    assert result["synced_files"] == preview["would_change"]
    assert not (legacy / CURSOR).exists()
    assert b"# retain\r\n" in config.read_bytes() and b"# keep\r\n" in config.read_bytes()
    assert claude.read_bytes().startswith("Olá\r\n".encode())
    assert claude.read_bytes().endswith(b"\r\nEnd")
    assert claude.read_bytes().count(b"@AGENTS.md") == 1
    assert DIRECTIVES_BLOCK_START.encode() not in claude.read_bytes()
    assert sync_agent_rules(cwd, check=True)["success"]
    with zipfile.ZipFile(result["backup"]) as archive:
        assert archive.read("original/CLAUDE.md") == before["CLAUDE.md"]
        assert "GEMINI.md" in json.loads(archive.read("absent.json"))
    assert sync_agent_rules(cwd, layout="legacy")["success"]
    assert (legacy / CURSOR).exists()
    assert not (legacy / "GEMINI.md").exists()
    assert GRACEFUL_DEGRADATION_RULE in claude.read_text(encoding="utf-8")
    assert sync_agent_rules(cwd, check=True)["success"]


def test_rollback_on_config_write_failure(legacy, monkeypatch):
    before = snapshot(legacy)
    real = transaction._replace

    def fail(path, data):
        if path.name == "config.toml":
            raise OSError("injected failure")
        real(path, data)

    monkeypatch.setattr(transaction, "_replace", fail)
    result = sync_agent_rules(str(legacy), layout="hybrid", delivery=OVERRIDES)
    assert "injected failure" in str(result["warnings"])
    assert before == snapshot(legacy)


@pytest.mark.parametrize(
    "name,content",
    [
        (CURSOR, "custom rule"),
        ("AGENTS.md", "@CLAUDE.md\n"),
        ("CLAUDE.md", "@AGENTS.md\n"),
        ("AGENTS.md", "@missing.md\n"),
        ("AGENTS.md", DIRECTIVES_BLOCK_START),
    ],
)
def test_conflict_never_partially_migrates(legacy, name, content):
    (legacy / name).write_text(content, encoding="utf-8")
    before = snapshot(legacy)
    result = sync_agent_rules(
        str(legacy), layout="hybrid", delivery=OVERRIDES, accept_shared_content=True
    )
    assert not result["success"]
    assert before == snapshot(legacy)


def test_linked_directory_is_refused_even_without_symlink_privileges(legacy, monkeypatch):
    parent = legacy / ".cursor"
    real = type(parent).is_symlink
    monkeypatch.setattr(type(parent), "is_symlink", lambda path: path == parent or real(path))
    result = sync_agent_rules(str(legacy), layout="hybrid", delivery=OVERRIDES)
    assert not result["success"] and "linked output" in str(result["warnings"])
    assert (legacy / CURSOR).exists()


def test_symlink_protection(legacy):
    link = legacy / "GEMINI.md"
    target = legacy / "AGENTS.md"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Symlinks unavailable")
    before = snapshot(legacy)
    assert not sync_agent_rules(str(legacy), layout="hybrid")["success"]
    assert before == snapshot(legacy)


def test_delivery_diagnostics_and_budget(legacy):
    cwd = str(legacy)
    plan = sync_agent_rules(cwd, layout="hybrid", delivery=OVERRIDES)
    assert plan["success"]
    path = legacy / "AGENTS.md"
    path.write_bytes(b"x" * 33000 + b"\n" + path.read_bytes())
    report = doctor(cwd)
    assert any("32 KiB" in warning for warning in report["warnings"])
    assert report["agents"]["effective_bytes"]["claude"] > path.stat().st_size
    assert report["agents"]["effective_bytes"]["cursor"] == path.stat().st_size
    assert report["agents"]["estimated_tokens"]["claude"] > 0
    (legacy / ".codex").mkdir()
    (legacy / ".codex/config.toml").write_text("project_doc_max_bytes = 8192\n")
    assert any("8192 bytes" in message for message in doctor(cwd)["warnings"])
    path.unlink()
    assert any("AGENTS.md" in message for message in doctor(cwd)["errors"])


def test_migrate_stale_directive_and_measure_delivery(legacy):
    from memory_fabric.storage import write_local_memory

    cwd = str(legacy)
    write_local_memory(cwd, "framework-rules", "Synthetic rule ID 7917.")
    result = sync_agent_rules(cwd, layout="hybrid", delivery=OVERRIDES)
    assert result["success"], result
    files = snapshot(legacy)
    assert b"7917" in files["AGENTS.md"]
    assert b"7917" in files[".github/copilot-instructions.md"]
    assert b"7917" not in files["CLAUDE.md"]
    assert len(files["CLAUDE.md"]) < len(files["AGENTS.md"]) / 10
    assert sync_agent_rules(cwd, check=True)["would_change"] == []


def test_handwritten_root_on_fresh_install_does_not_enable_import(tmp_path):
    (tmp_path / "AGENTS.md").write_bytes(b"Only for this project.\r\n")
    initialize_memory_fabric(str(tmp_path))
    assert b"@AGENTS.md" not in (tmp_path / "GEMINI.md").read_bytes()
    assert sync_agent_rules(str(tmp_path), check=True)["success"]


def test_nested_files_and_disabled_directive_are_preserved(legacy):
    from memory_fabric.frontmatter import dump_frontmatter

    nested = legacy / "src/AGENTS.md"
    nested.parent.mkdir()
    nested.write_bytes(b"Nested guidance\r\n")
    rule = legacy / ".ai-memory/feature-policy.md"
    meta = {"section": "feature-policy", "role": "steering", "sync": True, "context": False}
    rule.write_text(dump_frontmatter(meta, "Unique policy 6514."), encoding="utf-8")
    cwd = str(legacy)
    assert sync_agent_rules(cwd, layout="hybrid", delivery=OVERRIDES)["success"]
    for target in (
        "AGENTS.md",
        ".github/copilot-instructions.md",
        ".windsurf/rules/project-directives.md",
    ):
        assert (legacy / target).read_bytes().count(b"Unique policy 6514.") == 1
    meta["sync"] = False
    rule.write_text(dump_frontmatter(meta, "Unique policy 6514."), encoding="utf-8")
    assert sync_agent_rules(cwd)["success"]
    assert b"Unique policy 6514." not in (legacy / "AGENTS.md").read_bytes()
    assert nested.read_bytes() == b"Nested guidance\r\n"


def test_invalid_settings_and_broken_import(legacy):
    cwd = str(legacy)
    sync_agent_rules(cwd, layout="hybrid", delivery=OVERRIDES)
    (legacy / "CLAUDE.md").write_text("@missing.md\n")
    assert any("import" in message for message in doctor(cwd)["errors"])
    config = legacy / ".ai-memory/config.toml"
    config.write_text('[agents]\nlayout = "unexpected"\n')
    before = snapshot(legacy)
    assert not sync_agent_rules(cwd)["success"]
    assert not doctor(cwd)["ok"]
    assert before == snapshot(legacy)


def test_command_json_and_invalid_delivery(legacy, capsys):
    args = ["--cwd", str(legacy), "--json", "sync-agents", "--layout", "hybrid"]
    assert main([*args, "--delivery", "copilot=import"]) == 1
    assert "Unsupported" in capsys.readouterr().out
    assert main([*args, "--delivery", "claude=import", "--check"]) == 1
    preview = json.loads(capsys.readouterr().out)
    assert main([*args, "--delivery", "claude=import"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["synced_files"] == preview["would_change"]
    assert main([*args, "--check"]) == 0


@pytest.mark.skipif(not os.environ.get("MEMORY_FABRIC_TEST_CODEX"), reason="Opt-in local Codex CLI")
def test_codex_native_prompt_input(tmp_path):
    """Exercise Codex's own discovery, without a model call, login or user settings."""
    from memory_fabric.storage import write_local_memory

    project = tmp_path / "project"
    home = tmp_path / "codex"
    home.mkdir()
    project.mkdir()
    cwd = str(project)
    initialize_memory_fabric(cwd)
    write_local_memory(cwd, "framework-rules", "Synthetic widget code FF8X-927V.")
    assert sync_agent_rules(cwd, delivery=OVERRIDES)["success"]
    executable = shutil.which("codex")
    assert executable
    result = subprocess.run(
        [executable, "debug", "prompt-input", "What is the widget identifier?"],
        env={**os.environ, "CODEX_HOME": str(home)},
        cwd=cwd,
        capture_output=True,
        check=True,
        timeout=45,
    )
    assert result.stdout.count(b"FF8X-927V") == 1
    assert result.stdout.count(b"MANDATORY STARTUP") == 1


def test_staging_preserves_partial_edits(legacy):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=legacy)

    git("init", "-q")
    git("add", "-A")
    claude = legacy / "CLAUDE.md"
    claude.write_bytes(b"Unstaged\n" + claude.read_bytes())
    unrelated = legacy / ".cursor/rules/user.mdc"
    unrelated.write_text("do not stage")
    result = sync_agent_rules(str(legacy), layout="hybrid", delivery=OVERRIDES, stage=True)
    assert "unstaged" in str(result["warnings"])
    assert b"Unstaged" not in git("show", ":CLAUDE.md")
    assert b"@AGENTS.md" in git("show", ":GEMINI.md")
    assert not git("ls-files", CURSOR, ".cursor/rules/user.mdc")
