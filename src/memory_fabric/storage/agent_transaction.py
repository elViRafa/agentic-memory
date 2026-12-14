"""Apply a validated delivery plan and stage only clean generated paths."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import zipfile
from pathlib import Path
from uuid import uuid4

from memory_fabric.paths import local_memory_dir
from memory_fabric.storage.agent_delivery import safe_path


def read(path: Path) -> bytes | None:
    return path.read_bytes() if path.exists() else None


def _replace(path: Path, data: bytes | None) -> None:
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{uuid4().hex}.tmp"
    try:
        with tmp.open("xb") as out:
            out.write(data)
        if path.exists():
            tmp.chmod(stat.S_IMODE(path.stat().st_mode))
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode:
        raise ValueError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def apply_changes(
    root: Path,
    original: dict[Path, bytes | None],
    changes: dict[Path, bytes | None],
    *,
    backup: bool,
    stage: bool,
    warnings: list[str],
) -> str | None:
    archive = None
    if backup:
        archive = safe_path(
            root, local_memory_dir(root) / "private" / "agent-layout" / f"{uuid4().hex}.zip"
        )
        archive.parent.mkdir(exist_ok=True, parents=True)
        with archive.open("xb") as stream, zipfile.ZipFile(stream, "w") as z:
            if os.name != "nt":
                archive.chmod(0o600)
            absent = []
            for path in changes:
                name = path.relative_to(root).as_posix()
                data = original[path]
                if data is None:
                    absent.append(name)
                else:
                    z.writestr("original/" + name, data)
            z.writestr("absent.json", json.dumps(absent))
    eligible = []
    if stage:
        for path in changes:
            rel = path.relative_to(root).as_posix()
            status = _git(
                root, "status", "--porcelain", "--untracked-files=all", "--ignored", "--", rel
            )
            if status and (status[1] != " " or status[0] in "DU"):
                warnings.append(f"Left unstaged edits or ignored path out of commit: {rel}")
            else:
                eligible.append(rel)
    written: list[Path] = []
    try:
        for path, data in changes.items():
            if read(safe_path(root, path)) != original[path]:
                raise ValueError(f"Concurrent edit detected: {path}")
            _replace(path, data)
            written.append(path)
            if read(path) != data:
                raise OSError(f"Could not verify {path}")
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        failures = []
        for path in reversed(written):
            try:
                _replace(path, original[path])
            except OSError as error:
                failures.append(str(error))
        if failures:
            raise OSError(f"{exc}. Restore from {archive}: {failures}") from exc
        raise
    if eligible:
        try:
            for rel in eligible:
                if read(root / rel) != changes[root / rel]:
                    raise ValueError(f"Concurrent change before staging: {rel}")
            _git(root, "add", "-A", "--", *eligible)
        except (ValueError, OSError) as exc:
            warnings.append(f"Files synchronized but staging failed: {exc}")
    return str(archive) if archive else None
