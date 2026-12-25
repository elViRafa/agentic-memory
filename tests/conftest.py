"""Keep test workspaces out of the user's Field Diary."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolate_field_diary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Some tests remove their own home override. Re-establish isolation per test
    # so later budget checks cannot inherit the developer's Tier 0 directives.
    monkeypatch.setenv("MEMORY_FABRIC_DIARY", "0")
    monkeypatch.setenv("MEMORY_FABRIC_HOME", str(tmp_path / "memory-fabric-home"))
