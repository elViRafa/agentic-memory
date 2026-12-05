from pathlib import Path

from memory_fabric.cli import main
from memory_fabric.eval.memory_quality import evaluate_memory_quality
from memory_fabric.storage import initialize_memory_fabric, read_section, write_local_memory
from memory_fabric.storage.bootstrap import bootstrap_steering


def _sample_repo(root: Path) -> None:
    (root / "frontend").mkdir()
    (root / "tests").mkdir()
    (root / "pyproject.toml").write_text(
        '[project]\nname = "controle-gastos"\nrequires-python = ">=3.11"\n'
        'dependencies = ["fastapi>=0.1"]\n[tool.pytest.ini_options]\ntestpaths = ["tests"]\n',
        encoding="utf-8",
    )
    (root / "frontend" / "package.json").write_text(
        '{"dependencies":{"react":"1"},"scripts":{"test":"vitest", "build":"vite build"}}',
        encoding="utf-8",
    )
    (root / "README.md").write_text(
        "# Controle-gastos\n\nSQLite stores reconciled expenses.\n\n"
        "## Glossário\n\n- **Agenda** — calendário de gastos previstos.\n"
        "- Inbox — transações importadas aguardando revisão.\n"
        "- Conciliação — cruzamento de compras com avisos do banco.\n"
        "- FIN-03 — etapa que consolida extratos e débitos.\n",
        encoding="utf-8",
    )


def test_bootstrap_preview_apply_and_repeat(tmp_path: Path, capsys) -> None:
    _sample_repo(tmp_path)
    cwd = str(tmp_path)
    assert main(["--cwd", cwd, "bootstrap"]) == 0
    output = capsys.readouterr().out
    for term in ("FastAPI", "React", "SQLite", "pytest", "Agenda", "Inbox", "Conciliação"):
        assert term in output
    assert not (tmp_path / "AGENTS.md").exists()
    assert main(["--cwd", cwd, "bootstrap", "--apply"]) == 1
    initialize_memory_fabric(cwd)
    first = bootstrap_steering(cwd)
    assert first == bootstrap_steering(cwd)
    assert main(["--cwd", cwd, "bootstrap", "--apply"]) == 0
    checks = {check["id"]: check["status"] for check in evaluate_memory_quality(cwd)["checks"]}
    assert checks["framework-rules_useful"] == checks["ubiquitous-language_useful"] == "pass"
    result = bootstrap_steering(cwd, apply=True)
    assert result["changed"] == []
    assert main(["--cwd", cwd, "sync-agents", "--check"]) == 0


def test_bootstrap_preserves_curated_short_steering(tmp_path: Path) -> None:
    _sample_repo(tmp_path)
    cwd = str(tmp_path)
    initialize_memory_fabric(cwd)
    write_local_memory(cwd, "framework-rules", "My own rule.", mode="replace")
    original = read_section(cwd, "framework-rules")
    result = bootstrap_steering(cwd, apply=True)
    assert result["preserved"] == ["framework-rules"]
    assert result["changed"] == ["ubiquitous-language"]
    assert read_section(cwd, "framework-rules") == original
