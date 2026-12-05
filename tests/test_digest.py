import subprocess
import sys
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

from memory_fabric.cli import main
from memory_fabric.frontmatter import dump_frontmatter
from memory_fabric.storage import initialize_memory_fabric
from memory_fabric.storage.digest import digest_memory, render_viewer, write_viewer


def test_digest_does_not_load_evaluation_and_package_exports_still_resolve(tmp_path: Path) -> None:
    program = """
import sys
from memory_fabric.cli import main

assert main(["--cwd", sys.argv[1], "digest", "--since", "2026-11-28"]) == 0
assert "memory_fabric.eval" not in sys.modules
assert "memory_fabric.client_hooks" not in sys.modules
assert "memory_fabric.diary" not in sys.modules

from memory_fabric import evaluate_memory_quality, initialize_memory_fabric
from memory_fabric.eval import evaluate_memory_quality as direct_eval
from memory_fabric.storage import initialize_memory_fabric as direct_init

assert evaluate_memory_quality is direct_eval
assert initialize_memory_fabric is direct_init
"""
    subprocess.run([sys.executable, "-c", program, str(tmp_path)], check=True, timeout=25)


def _note(root: Path, key: str, body: str, **metadata) -> None:
    path = root / ".ai-memory" / "memory-store" / f"{key}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_frontmatter({"store_path": key, **metadata}, body), encoding="utf-8")


def test_digest_dates_and_deterministic_output(tmp_path: Path, capsys) -> None:
    initialize_memory_fabric(str(tmp_path))
    _note(tmp_path, "episodic/2026-11-27", "Old daily log.", last_updated="2026-12-04")
    _note(tmp_path, "episodic/2026-11-28", "Recorded on the inclusive boundary.")
    _note(
        tmp_path, "failures/repeat", "Reproduced twice.", last_updated="2026-12-04", occurrences=2
    )
    _note(
        tmp_path,
        "decisions/active",
        "Implemented.",
        last_updated="2026-12-04",
        title="<script>Title</script>",
    )
    _note(tmp_path, "reviews/draft", "Pending review.", last_updated="2026-12-04")
    _note(tmp_path, "decisions/private/omit", "Private draft.", last_updated="2026-12-04")
    _note(tmp_path, "decisions/nested/current", "Nested decision.", last_updated="2026-12-03")
    actual = digest_memory(str(tmp_path), today=date(2026, 12, 4))
    assert actual == digest_memory(str(tmp_path), "2026-11-28")
    assert "2026-11-27" not in actual and "Pending review" not in actual
    assert "Recorded on the inclusive boundary" in actual
    assert "Nested decision" in actual and "Private draft" not in actual
    assert actual.index("decisions/active") < actual.index("failures/repeat")
    assert "2 occurrences" in actual and "<script>" not in actual and "&lt;script&gt;" in actual
    export = tmp_path / "output" / "recent.md"
    assert (
        main(["--cwd", str(tmp_path), "digest", "--since", "2026-11-28", "--out", str(export)]) == 0
    )
    assert export.read_bytes() == actual.encode()
    assert main(["--cwd", str(tmp_path), "digest", "--since", "2026-11-28"]) == 0
    assert capsys.readouterr().out.endswith(actual)


@pytest.mark.parametrize("since", ["0d", "one week", "2026-02-30", "100000000000d"])
def test_digest_rejects_invalid_dates(tmp_path: Path, since: str) -> None:
    with pytest.raises(ValueError, match="--since"):
        digest_memory(str(tmp_path), since)


class _Markup(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags = []
        self.hrefs = []

    def handle_starttag(self, tag, attrs) -> None:
        self.tags.append(tag)
        self.hrefs.extend(value for key, value in attrs if key == "href")


def test_offline_viewer_escapes_notes_and_links_cycles(tmp_path: Path) -> None:
    initialize_memory_fabric(str(tmp_path))
    hostile = (
        "<script>alert(1)</script>\n![img](https://example.test/track)\n<img src=x onerror=run()>"
    )
    _note(tmp_path, "ops/current-posture", hostile, role="posture", title="<svg onload=run()>")
    _note(tmp_path, "ops/old-posture", "No longer active.", role="posture", closed_at="2026-11-01")
    _note(tmp_path, "decisions/a", "First decision.", superseded_by="decisions/b")
    _note(tmp_path, "decisions/b", "Second decision.", superseded_by="decisions/a")
    _note(tmp_path, "decisions/c", "Dangling.", superseded_by="decisions/missing")
    _note(tmp_path, "failures/repeat", "Failure report.", occurrences="7")
    output = render_viewer(str(tmp_path))
    assert "No longer active" not in output
    assert "Architecture Map" in output and "decisions/missing (missing)" in output
    assert "&lt;script&gt;" in output and "<td>7</td>" in output
    parsed = _Markup()
    parsed.feed(output)
    assert not set(parsed.tags) & {"script", "svg", "img", "iframe"}
    assert all(href.startswith("#") for href in parsed.hrefs)
    assert sum(href.startswith("#closure-") for href in parsed.hrefs) == 2
    assert main(["--cwd", str(tmp_path), "view"]) == 0
    assert write_viewer(str(tmp_path)).read_bytes() == output.encode()
