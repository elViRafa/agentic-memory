"""Resolve explicitly linked workspaces and enumerate their granular memory."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from memory_fabric.paths import LOCAL_MEMORY_DIR, MEMORY_STORE_DIR, project_root, validate_cwd
from memory_fabric.storage._shared import _is_searchable_memory_path, _iter_markdown_files

_NAME = re.compile(r"[\w][\w.-]*\Z")


@dataclass(frozen=True)
class RelatedRepo:
    name: str
    root: Path

    @property
    def memory(self) -> Path:
        return self.root / LOCAL_MEMORY_DIR

    @property
    def label(self) -> str:
        return f"[related:{self.name}]"

    def notes(self) -> Iterator[Path]:
        store = self.memory / MEMORY_STORE_DIR
        # Also reject junctions and symlinked descendants that leave the store.
        if store.resolve() != store:
            return
        for path in _iter_markdown_files(store):
            try:
                if path.resolve().is_relative_to(store) and _is_searchable_memory_path(
                    self.memory, path
                ):
                    yield path
            except (OSError, RuntimeError):
                continue


def load_related_repos(cwd: str | Path, warnings: list[str]) -> dict[str, RelatedRepo]:
    """Return the available, unambiguous aliases from the caller's config."""
    root = project_root(cwd)
    config = root / LOCAL_MEMORY_DIR / "config.toml"
    try:
        with config.open("rb") as stream:
            setting = tomllib.load(stream).get("related_repos", [])
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        warnings.append(f"Could not read related_repos: {exc}")
        return {}

    if isinstance(setting, dict):
        entries = list(setting.items())
    elif isinstance(setting, list):
        entries = [(Path(value).name if isinstance(value, str) else "", value) for value in setting]
    else:
        warnings.append("related_repos must be a list of paths or a map of names to paths.")
        return {}

    groups: dict[str, list[tuple[str, str]]] = {}
    for name, value in entries:
        if not _NAME.fullmatch(name) or not isinstance(value, str) or not value.strip():
            warnings.append("Skipped invalid related_repos entry. Use a repository name and path.")
            continue
        groups.setdefault(name.casefold(), []).append((name, value))

    repos = {}
    for key, candidates in groups.items():
        if len(candidates) != 1:
            warnings.append(f"Related repository name {key!r} is ambiguous. Use explicit aliases.")
            continue
        name, value = candidates[0]
        try:
            target = validate_cwd(root / Path(value).expanduser())
            if target == root:
                warnings.append(f"Related repository {name!r} refers to the current workspace.")
                continue
        except (ValueError, OSError, RuntimeError):
            warnings.append(f"Related repository {name!r} is unavailable.")
            continue
        repos[key] = RelatedRepo(name, target)
    return repos


def distinct_repos(repos: dict[str, RelatedRepo]) -> Iterator[RelatedRepo]:
    """Scan a checkout once even when several aliases can resolve evidence."""
    seen = set()
    for repo in repos.values():
        if repo.root not in seen:
            seen.add(repo.root)
            yield repo
