"""Keep test workspaces out of the user's Field Diary."""

from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True, scope="session")
def isolate_field_diary(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    with pytest.MonkeyPatch.context() as env:
        env.setenv("MEMORY_FABRIC_DIARY", "0")
        env.setenv("MEMORY_FABRIC_HOME", str(tmp_path_factory.mktemp("memory-fabric-home")))
        yield
