"""Synthetic roots exercise the scan boundary without changing a real store."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from memory_fabric.storage import index, search


@pytest.fixture
def roots(tmp_path, monkeypatch):
    local = tmp_path / "local"
    glob = tmp_path / "global"
    for root in (local, glob):
        root.mkdir()
    monkeypatch.setattr(search, "local_memory_dir", lambda cwd: local)
    monkeypatch.setattr(search, "global_memory_dir", lambda: glob)
    monkeypatch.setattr(index, "sync_index", lambda cwd: None)
    monkeypatch.setattr(search, "_CANDIDATE_CAP", 3)
    return local, glob


def query(roots):
    return search.keyword_search(str(roots[0]), "divisao transacao", max_results=2)


@pytest.mark.parametrize("backend", ["python", "rg"])
def test_overflow_prunes_ignored_subtrees_and_recovers_other_root(roots, monkeypatch, backend):
    local, glob = roots
    if backend == "python":
        monkeypatch.setattr(shutil, "which", lambda *a: None)
    elif not shutil.which("rg"):
        pytest.skip("needs rg")
    for i in range(5):
        (local / f"a{i}.md").write_text("divisao")
    # No matching body. A literal path list from rg alone loses the target.
    target = glob / "Z São — divisão transação [A] #1.md"
    target.write_text("Unique payload. " + "filler " * 16000, encoding="utf8")
    ignored = [
        local / "private",
        local / "snapshots",
        local / "candidates",
        local / "evals",
        local / "memory-store" / "reviews",
    ]
    for folder in ignored:
        folder.mkdir(parents=True)
        (folder / "divisao-transacao.md").write_text("divisao transacao")
    real = os.scandir
    scans = []

    def observe(path):
        scans.append(Path(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", observe)
    hits = query(roots)
    assert [x["path"] for x in hits] == [str(target)]
    assert not set(ignored).intersection(scans)
    assert scans.count(local) == 1


def test_hard_link_and_non_markdown_are_not_searchable(roots, tmp_path, monkeypatch):
    local, glob = roots
    other = tmp_path / "other.md"
    other.write_text("divisao transacao")
    (glob / "alias.md").hardlink_to(other)
    (local / "hidden.txt").write_text("divisao transacao")
    assert not query(roots)
    monkeypatch.setattr(shutil, "which", lambda *a: None)
    assert not query(roots)


def test_no_redirected_directory_walk(roots, tmp_path, monkeypatch):
    local, _ = roots
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "divisao-transacao.md").write_text("divisao transacao")
    shortcut = local / "shortcut"
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(shortcut), str(outside)], check=True)
    else:
        shortcut.symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(shutil, "which", lambda *a: None)
    real = os.scandir

    def observe(path):
        assert Path(path) != shortcut
        return real(path)

    monkeypatch.setattr(os, "scandir", observe)
    assert not query(roots)


def test_close_does_not_modify_a_hard_link(tmp_path):
    from memory_fabric.storage.close import close_store_file

    original = tmp_path / "original.md"
    original.write_text("---\ntitle: Hold\n---\nPreserve this.", encoding="utf8")
    before = original.read_bytes()
    target = tmp_path / "alias.md"
    target.hardlink_to(original)
    assert not close_store_file(tmp_path, "alias", successor="replacement")
    assert original.read_bytes() == before
