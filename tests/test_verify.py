"""Self-verifying citations: evidence refs that resolve, or get flagged."""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from memory_fabric.cli import main
from memory_fabric.eval import evaluate_memory_fabric as _async_evaluate_memory_fabric
from memory_fabric.frontmatter import parse_frontmatter
from memory_fabric.storage import (
    initialize_memory_fabric,
    keyword_search,
    verify_evidence,
    write_memory_store,
)


def evaluate_memory_fabric(*args, **kwargs):
    return asyncio.run(_async_evaluate_memory_fabric(*args, **kwargs))


class VerifyEvidenceTests(unittest.TestCase):
    def test_existing_path_evidence_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            (Path(temp) / "auth.py").write_text("def login():\n    pass\n", encoding="utf-8")
            write_memory_store(
                temp,
                "architecture/auth",
                "JWT auth.",
                title="Auth",
                evidence=["auth.py", "auth.py:1"],
            )

            result = verify_evidence(temp)
            self.assertTrue(result["ok"])
            self.assertEqual(result["checked_files"], 1)
            self.assertEqual(result["broken"], [])

    def test_missing_file_evidence_is_flagged_and_marked(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "architecture/gone",
                "References a file that will be deleted.",
                title="Gone",
                evidence=["does-not-exist.py"],
            )

            result = verify_evidence(temp, mark_broken=True)
            self.assertFalse(result["ok"])
            self.assertEqual(len(result["broken"]), 1)
            self.assertIn("does-not-exist.py", result["broken"][0]["problems"][0])
            self.assertIn("store/architecture/gone", result["marked_broken"])

            store_file = Path(temp) / ".ai-memory" / "memory-store" / "architecture" / "gone.md"
            metadata, _ = parse_frontmatter(store_file.read_text(encoding="utf-8"))
            self.assertEqual(metadata.get("review_status"), "broken-evidence")

    def test_stale_line_replaces_broken_marker_and_restores_recall(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "architecture/line-ref",
                "The ledger reconcile invariant cites a line past EOF.",
                title="Line Ref",
                evidence=["short.py:999"],
            )
            self.assertFalse(verify_evidence(temp)["ok"])
            self.assertNotIn(
                "store:architecture/line-ref",
                [hit["section"] for hit in keyword_search(temp, "ledger reconcile invariant")],
            )
            (Path(temp) / "short.py").write_text("one line\n", encoding="utf-8")

            result = verify_evidence(temp)
            self.assertTrue(result["ok"])
            self.assertEqual(result["broken"], [])
            self.assertIn("999", result["stale_lines"][0]["problems"][0])
            store_file = Path(temp) / ".ai-memory/memory-store/architecture/line-ref.md"
            metadata, _ = parse_frontmatter(store_file.read_text(encoding="utf-8"))
            self.assertEqual(metadata["review_status"], "stale-line")
            self.assertIn(
                "store:architecture/line-ref",
                [hit["section"] for hit in keyword_search(temp, "ledger reconcile invariant")],
            )
            (Path(temp) / "short.py").write_text("one line\n" * 999, encoding="utf-8")
            self.assertEqual(verify_evidence(temp)["cleared"], ["store/architecture/line-ref"])

    def test_no_mark_leaves_file_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp, "architecture/gone", "x", title="Gone", evidence=["missing.py"]
            )
            verify_evidence(temp, mark_broken=False)
            store_file = Path(temp) / ".ai-memory" / "memory-store" / "architecture" / "gone.md"
            metadata, _ = parse_frontmatter(store_file.read_text(encoding="utf-8"))
            self.assertNotIn("review_status", metadata)

    def test_unverifiable_ref_kinds_are_skipped_not_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "architecture/pr-ref",
                "x",
                title="PR Ref",
                evidence=[
                    "pr:123",
                    "https://example.com/thing",
                    "hf://org/model",
                    "s3://bucket/asset",
                    "~/outside/file.py",
                    "~\\outside\\file.py",
                ],
            )
            result = verify_evidence(temp)
            self.assertTrue(result["ok"])
            self.assertEqual(len(result["skipped"]), 6)

    def test_store_references_resolve_in_the_selected_store(self) -> None:
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as snapshot:
            initialize_memory_fabric(temp)
            initialize_memory_fabric(snapshot)
            write_memory_store(snapshot, "fine-tuning/some-note", "Snapshot-only target.")
            write_memory_store(
                snapshot,
                "decisions/ref",
                "Cites another note in three ways.",
                evidence=[
                    "fine-tuning/some-note",
                    "store:fine-tuning/some-note",
                    ".ai-memory/memory-store/fine-tuning/some-note.md",
                ],
            )
            snapshot_memory = Path(snapshot) / ".ai-memory"
            result = verify_evidence(temp, mark_broken=False, memory_dir=snapshot_memory)
            self.assertTrue(result["ok"])
            self.assertEqual(result["skipped"], [])
            self.assertEqual(result["checked_files"], 1)

            write_memory_store(
                snapshot,
                "decisions/missing",
                "Missing citation.",
                evidence=["store:fine-tuning/not-here"],
            )
            result = verify_evidence(temp, mark_broken=False, memory_dir=snapshot_memory)
            self.assertFalse(result["ok"])
            self.assertEqual(
                result["broken"][0]["problems"], ["store entry not found: fine-tuning/not-here"]
            )

    def test_cli_check_modes_preserve_bytes_and_only_apply_updates(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(temp, "decisions/ref", "Missing citation.", evidence=["missing.py"])
            store_file = Path(temp) / ".ai-memory/memory-store/decisions/ref.md"
            original = store_file.read_bytes()
            argv = ["--cwd", temp, "--json", "verify"]

            for flags in ([], ["--check"], ["--no-mark"]):
                with self.subTest(flags=flags), contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main(argv + flags), 1)
                    self.assertEqual(json.loads(output.getvalue())["marked_broken"], [])
                    self.assertEqual(store_file.read_bytes(), original)

            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main([*argv, "--apply"]), 1)
                self.assertEqual(
                    json.loads(output.getvalue())["marked_broken"], ["store/decisions/ref"]
                )
            self.assertNotEqual(store_file.read_bytes(), original)

            (Path(temp) / "missing.py").write_text("", encoding="utf-8")
            write_memory_store(
                temp,
                "decisions/ref",
                "Advisory citation.",
                evidence=["missing.py:999"],
                mode="replace",
            )
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main([*argv, "--check"]), 0)
                self.assertEqual(len(json.loads(output.getvalue())["stale_lines"]), 1)

    def test_commit_ref_checked_against_real_repo(self) -> None:
        git = None
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            git = subprocess.run(["git", "--version"], capture_output=True, check=False)
        if not git or git.returncode != 0:
            self.skipTest("git not available")

        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(["git", "init", "-q"], cwd=temp, check=True)
            subprocess.run(["git", "config", "user.email", "t@t.com"], cwd=temp, check=True)
            subprocess.run(["git", "config", "user.name", "T"], cwd=temp, check=True)
            (Path(temp) / "f.py").write_text("x\n", encoding="utf-8")
            subprocess.run(["git", "add", "f.py"], cwd=temp, check=True)
            subprocess.run(["git", "commit", "-qm", "init"], cwd=temp, check=True)
            real_hash = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=temp, capture_output=True, text=True, check=True
            ).stdout.strip()

            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/real-and-fake",
                "x",
                title="Real And Fake",
                evidence=[f"commit:{real_hash}", "commit:0000000000000000000000000000000000000f"],
            )

            result = verify_evidence(temp)
            self.assertFalse(result["ok"])
            self.assertEqual(len(result["broken"][0]["problems"]), 1)
            self.assertIn("0000000", result["broken"][0]["problems"][0])

    def test_verify_clears_marker_when_evidence_resolves_again(self) -> None:
        """P-14: a passing verify removes review_status: broken-evidence."""
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "schemas/flaky",
                "Cites a file that appears later.",
                title="Flaky",
                evidence=["late.py"],
            )
            first = verify_evidence(temp)
            self.assertFalse(first["ok"])

            (Path(temp) / "late.py").write_text("x = 1\n", encoding="utf-8")
            second = verify_evidence(temp)
            self.assertTrue(second["ok"])
            self.assertIn("store/schemas/flaky", second["cleared"])

            store_file = Path(temp) / ".ai-memory" / "memory-store" / "schemas" / "flaky.md"
            metadata, _ = parse_frontmatter(store_file.read_text(encoding="utf-8"))
            self.assertNotIn("review_status", metadata)

    def test_replace_then_verify_full_cycle_leaves_no_marker(self) -> None:
        """P-14 end-to-end, exactly as the real-world test campaign ran it."""
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            (Path(temp) / "models.py").write_text("class Task:\n    pass\n", encoding="utf-8")
            write_memory_store(
                temp,
                "schemas/broken-evidence-test",
                "Cites a ghost.",
                title="Broken",
                evidence=["nonexistent_file.py:999"],
                mode="replace",
            )
            verify_evidence(temp)

            store_file = (
                Path(temp) / ".ai-memory" / "memory-store" / "schemas" / "broken-evidence-test.md"
            )
            metadata, _ = parse_frontmatter(store_file.read_text(encoding="utf-8"))
            self.assertEqual(metadata.get("review_status"), "broken-evidence")

            write_memory_store(
                temp,
                "schemas/broken-evidence-test",
                "Cites the real model.",
                title="Fixed",
                evidence=["models.py:1"],
                mode="replace",
            )
            result = verify_evidence(temp)
            self.assertTrue(result["ok"])
            metadata, _ = parse_frontmatter(store_file.read_text(encoding="utf-8"))
            self.assertNotIn("review_status", metadata)

    def test_verify_clears_marker_when_evidence_removed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(temp, "schemas/dropped", "x", title="Dropped", evidence=["gone.py"])
            verify_evidence(temp)

            # Rewrite without evidence at all — marker must not stick around.
            write_memory_store(
                temp, "schemas/dropped", "no more citations", mode="replace", evidence=[]
            )
            store_file = Path(temp) / ".ai-memory" / "memory-store" / "schemas" / "dropped.md"
            metadata, _ = parse_frontmatter(store_file.read_text(encoding="utf-8"))
            self.assertNotIn("review_status", metadata)

    def test_eval_flags_broken_evidence_without_mutating_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(temp, "architecture/gone", "x", title="Gone", evidence=["nope.py"])

            result = evaluate_memory_fabric(temp, save_report=False)
            check_ids = [
                check["id"] for category in result["categories"] for check in category["checks"]
            ]
            self.assertIn("store/architecture/gone_evidence_broken", check_ids)

            store_file = Path(temp) / ".ai-memory" / "memory-store" / "architecture" / "gone.md"
            metadata, _ = parse_frontmatter(store_file.read_text(encoding="utf-8"))
            self.assertNotIn("review_status", metadata)


if __name__ == "__main__":
    unittest.main()
