"""R0-R6 retrieval, ranking, search-filter, review, and hook-guard tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from memory_fabric.eval.memory_quality import _evaluate_retrieval_quality
from memory_fabric.frontmatter import dump_frontmatter
from memory_fabric.storage import (
    context_for_task,
    initialize_memory_fabric,
    keyword_search,
    read_combined_context,
    write_memory_store,
)
from memory_fabric.storage.failures import write_failure_memory
from memory_fabric.storage.hook_guard import evaluate_hook_payload, run_hook_guard
from memory_fabric.storage.index import delete_index
from memory_fabric.storage.ranking import bm25_scores, slugify, tokenize
from memory_fabric.storage.review import drop_review, list_pending_reviews, promote_review
from memory_fabric.storage.verify import verify_evidence


def _write_store_file(
    temp: str,
    store_path: str,
    body: str,
    *,
    priority: str = "medium",
    title: str | None = None,
    summary: str | None = None,
    last_updated: str = "2026-08-01T00:00:00-04:00",
) -> None:
    root = Path(temp) / ".ai-memory" / "memory-store"
    parts = store_path.split("/")
    dest = root.joinpath(*parts[:-1])
    dest.mkdir(parents=True, exist_ok=True)
    display = title or parts[-1].replace("-", " ").title()
    metadata = {
        "store_path": store_path,
        "title": display,
        "summary": summary or f"{display} — project memory entry.",
        "priority": priority,
        "tags": ["test"],
        "schema_version": "1.3",
        "last_updated": last_updated,
    }
    (dest / f"{parts[-1]}.md").write_text(dump_frontmatter(metadata, body), encoding="utf-8")


class RankingUnitTests(unittest.TestCase):
    def test_slugify_transliterates_portuguese(self) -> None:
        self.assertEqual(slugify("seção de importação"), "secao-de-importacao")
        self.assertEqual(slugify("gráfico"), "grafico")

    def test_tokenize_is_unicode_aware(self) -> None:
        tokens = tokenize("seção de importação")
        self.assertIn("secao", tokens)
        self.assertIn("importacao", tokens)

    def test_bm25_rare_term_in_short_doc_beats_common_term_in_long_doc(self) -> None:
        query = tokenize("merge-by-cpf")
        short = tokenize("ADR: we chose merge-by-cpf for the cadastro join.")
        long = tokenize("journal " * 400 + " the the the the work work work")
        scores = bm25_scores(query, [long, short])
        self.assertGreater(scores[1], scores[0])


class BudgetHonestyTests(unittest.TestCase):
    def test_cap_section_text_67_char_summary_at_80_token_budget(self) -> None:
        # Keep a timeout outside the packer so the old fixed point fails the test.
        probe = """
from memory_fabric.storage._shared import estimate_tokens
from memory_fabric.storage.context import _cap_section_text, _file_share_cap_tokens

cap = _file_share_cap_tokens(80)
for length in range(67, 94):
    summary = {"summary": "s" * (length - len("Summary: \\n\\n"))}
    text, truncated = _cap_section_text("body " * 200, summary, cap)
    assert truncated and text.endswith("[truncated]\\n")
    assert estimate_tokens(text) <= cap, (length, estimate_tokens(text), cap)

for cap in (0, 1, 4, 24, 25, 30, 100):
    for body in ("a" * 95, "line one\\n" + "z" * 300, "line\\n" * 100):
        text, _ = _cap_section_text(body, {}, cap)
        assert estimate_tokens(text) <= cap, (cap, text)
"""
        env = {**os.environ, "MEMORY_FABRIC_FILE_SHARE_CAP": "0.25"}
        subprocess.run([sys.executable, "-c", probe], check=True, timeout=10, env=env)

    def test_bundle_never_exceeds_budget_on_varied_store_sizes(self) -> None:
        for n_files in (10, 50):
            with self.subTest(n=n_files), tempfile.TemporaryDirectory() as temp:
                initialize_memory_fabric(temp)
                for i in range(n_files):
                    _write_store_file(
                        temp,
                        f"bulk/entry-{i:03d}",
                        "x" * 800,
                        priority="medium",
                    )
                for budget in (400, 4000):
                    bundle = read_combined_context(temp, max_tokens=budget)
                    self.assertLessEqual(
                        bundle["estimated_tokens"],
                        bundle["token_budget"],
                        f"n={n_files} budget={budget} used={bundle['estimated_tokens']}",
                    )

    def test_compact_omission_line_not_per_section_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            for i in range(20):
                _write_store_file(temp, f"bulk/entry-{i:03d}", "keyword unique-" + ("z" * 4000))
            bundle = read_combined_context(temp, max_tokens=600, query="unique")
            self.assertLessEqual(bundle["estimated_tokens"], bundle["token_budget"])
            self.assertTrue(
                bundle["omitted_sections"],
                "20 large store files must overflow a 600-token budget",
            )
            self.assertIn("more sections omitted", bundle["text"])
            self.assertNotIn("omitted because it exceeded", bundle["text"])

    def test_steering_over_half_budget_emits_named_warning(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            rules = Path(temp) / ".ai-memory" / "framework-rules.md"
            text = rules.read_text(encoding="utf-8")
            rules.write_text(text + (" steer " * 2000), encoding="utf-8")
            bundle = read_combined_context(temp, max_tokens=4000)
            self.assertTrue(any("framework-rules" in w for w in bundle["warnings"]))
            self.assertTrue(any("Always-on steering" in w for w in bundle["warnings"]))

    def test_priority_survives_query_ranking(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(
                temp,
                "debt/resolved-item",
                "keyword keyword keyword keyword keyword leftover resolved",
                priority="low",
                title="Resolved leftover",
            )
            _write_store_file(
                temp,
                "architecture/core",
                "keyword once in a short architecture map",
                priority="high",
                title="Architecture core",
            )
            bundle = read_combined_context(temp, max_tokens=800, query="keyword")
            included = [s for s in bundle["included_sections"] if s.startswith("store/")]
            self.assertTrue(included)
            self.assertEqual(included[0], "store/architecture/core")

    def test_file_share_cap_stops_one_journal_monopolizing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(
                temp,
                "episodic/giant-journal",
                "journal " * 8000,
                priority="high",
                title="Giant journal",
            )
            for i in range(8):
                _write_store_file(
                    temp,
                    f"architecture/topic-{i}",
                    f"architecture topic {i} unique-marker-{i}",
                    priority="high",
                    title=f"Topic {i}",
                )
            os.environ["MEMORY_FABRIC_STARTUP_MODE"] = "full"
            try:
                bundle = read_combined_context(temp, max_tokens=2000, query="architecture topic")
            finally:
                os.environ.pop("MEMORY_FABRIC_STARTUP_MODE", None)
            arch = [s for s in bundle["included_sections"] if s.startswith("store/architecture/")]
            self.assertGreaterEqual(len(arch), 2)
            self.assertLessEqual(bundle["estimated_tokens"], bundle["token_budget"])

    def test_search_excludes_candidates_on_python_backend(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            cand = Path(temp) / ".ai-memory" / "candidates" / "snap" / "memory-store" / "noise.md"
            cand.parent.mkdir(parents=True, exist_ok=True)
            cand.write_text("only-in-candidates unique-needle-zzz", encoding="utf-8")
            with mock.patch("shutil.which", return_value=None):
                results = keyword_search(temp, "unique-needle-zzz")
            self.assertEqual(results, [])

    def test_search_results_are_score_ordered(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "decisions/rare-adr", "unique-xyzzy rare term in a short ADR")
            _write_store_file(
                temp,
                "episodic/long-journal",
                "the the the " * 200 + " unique-xyzzy",
            )
            with mock.patch("shutil.which", return_value=None):
                results = keyword_search(temp, "unique-xyzzy")
            self.assertGreaterEqual(len(results), 2)
            self.assertIn("score", results[0])
            self.assertGreaterEqual(results[0]["score"], results[1]["score"])
            self.assertEqual(results[0]["section"], "store:decisions/rare-adr")


class TokenSearchTests(unittest.TestCase):
    def test_sentence_query_matches_words_on_separate_lines(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(
                temp,
                "frontend/zones",
                "dashboard\n\nfilter\n\nzones\n",
            )
            with mock.patch("shutil.which", return_value=None):
                results = keyword_search(temp, "how does the dashboard filter zones")
            self.assertTrue(results)
            self.assertEqual(results[0]["section"], "store:frontend/zones")

    def test_short_keyword_still_hits(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "schemas/locale", "CustomerProfile includes locale.")
            with mock.patch("shutil.which", return_value=None):
                results = keyword_search(temp, "locale")
            self.assertEqual(results[0]["section"], "store:schemas/locale")
            self.assertIn("locale", results[0]["snippet"])

    def test_stopword_only_query_returns_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "frontend/zones", "dashboard filter zones")
            with mock.patch("shutil.which", return_value=None):
                results = keyword_search(temp, "how does the")
            self.assertEqual(results, [])

    def test_phrase_ranks_above_scattered_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "notes/exact", "dashboard filter zones")
            _write_store_file(
                temp,
                "notes/scattered",
                "\n".join(["dashboard alpha", "filter beta", "zones gamma"] * 30),
            )
            with mock.patch("shutil.which", return_value=None):
                results = keyword_search(temp, "dashboard filter zones")
            self.assertGreaterEqual(len(results), 2)
            self.assertEqual(results[0]["section"], "store:notes/exact")
            self.assertGreater(results[0]["score"], results[1]["score"])

    def test_folded_accents_match_on_python_backend(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "notes/import", "A secao de importacao ficou pronta.")
            with mock.patch("shutil.which", return_value=None):
                results = keyword_search(temp, "como ficou a seção de importação")
            self.assertTrue(results)
            self.assertEqual(results[0]["section"], "store:notes/import")

    def test_rg_searches_content_tokens_not_the_whole_sentence(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "frontend/zones", "dashboard filter zones")
            completed = mock.Mock(returncode=1, stdout="", stderr="")
            with (
                mock.patch("memory_fabric.storage.index.sync_index", return_value=None),
                mock.patch("shutil.which", return_value="/usr/bin/rg"),
                mock.patch("subprocess.run", return_value=completed) as run,
            ):
                results = keyword_search(temp, "how does the dashboard filter zones")
            command = run.call_args.args[0]
            self.assertNotIn("how does the dashboard filter zones", command)
            self.assertIn("dashboard", command)
            self.assertIn("filter", command)
            self.assertIn("zones", command)
            self.assertNotIn("how", command)
            self.assertNotIn("does", command)
            self.assertNotIn("the", command)
            self.assertEqual(results[0]["section"], "store:frontend/zones")
            self.assertEqual(results[0]["backend"], "python")

    def test_index_backend_is_used_when_available(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "frontend/zones", "dashboard filter zones")
            results = keyword_search(temp, "dashboard filter zones")
            self.assertTrue(results)
            self.assertEqual(results[0]["backend"], "index")
            self.assertEqual(results[0]["section"], "store:frontend/zones")


class IndexBuriedFileTests(unittest.TestCase):
    """Prove the 200-hit scan cap miss, then that index search recovers it."""

    N_COMMON = 210

    def _seed_buried(self, temp: str) -> None:
        initialize_memory_fabric(temp)
        for i in range(self.N_COMMON):
            _write_store_file(
                temp,
                f"bulk/common-{i:03d}",
                f"widget noise filler line {i}",
            )
        _write_store_file(
            temp,
            "decisions/buried-rare",
            "widget rarequux distinctive decision note",
            priority="high",
            title="Buried rare",
        )

    def test_scan_fallback_misses_file_past_candidate_cap(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            self._seed_buried(temp)
            with (
                mock.patch("memory_fabric.storage.index.sync_index", return_value=None),
                mock.patch("shutil.which", return_value=None),
            ):
                results = keyword_search(temp, "widget rarequux", max_results=10)
            sections = [r["section"] for r in results]
            self.assertNotIn(
                "store:decisions/buried-rare",
                sections,
                "scan fallback must miss the buried file so the index fix is measurable",
            )

    def test_index_search_finds_buried_rare_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            self._seed_buried(temp)
            results = keyword_search(temp, "widget rarequux", max_results=10)
            sections = [r["section"] for r in results]
            self.assertIn("store:decisions/buried-rare", sections)
            self.assertEqual(results[0]["section"], "store:decisions/buried-rare")
            self.assertEqual(results[0]["backend"], "index")

    def test_deleting_index_still_finds_sentence_via_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(
                temp,
                "frontend/zones",
                "dashboard\n\nfilter\n\nzones\n",
            )
            delete_index(temp)
            with (
                mock.patch("memory_fabric.storage.index.sync_index", return_value=None),
                mock.patch("shutil.which", return_value=None),
            ):
                results = keyword_search(temp, "how does the dashboard filter zones")
            self.assertTrue(results)
            self.assertEqual(results[0]["section"], "store:frontend/zones")
            self.assertEqual(results[0]["backend"], "python")

    def test_warm_index_search_detects_edits_and_deletions(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "decisions/lease", "legacy_lease_policy")
            path = Path(temp) / ".ai-memory" / "memory-store" / "decisions" / "lease.md"
            self.assertEqual(keyword_search(temp, "legacy_lease_policy")[0]["backend"], "index")
            mtime = path.stat().st_mtime_ns

            _write_store_file(temp, "decisions/lease", "active_lease_policy")
            os.utime(path, ns=(mtime, mtime + 2_000_000_000))
            self.assertEqual(keyword_search(temp, "legacy_lease_policy"), [])
            self.assertEqual(
                keyword_search(temp, "active_lease_policy")[0]["path"], str(path.resolve())
            )

            path.unlink()
            self.assertEqual(keyword_search(temp, "active_lease_policy"), [])


class SemanticSearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(
            mock.patch("memory_fabric.storage.ranking.recency_weight", return_value=1.0)
        )

    def tearDown(self) -> None:
        from memory_fabric.storage.semantic import set_embedder

        set_embedder(None)
        os.environ.pop("MEMORY_FABRIC_SEMANTIC", None)

    def test_absent_embedder_stays_lexical(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(
                temp,
                "decisions/jwt-auth",
                "ADR: we chose JWT for session authentication tokens.",
            )
            _write_store_file(
                temp,
                "notes/unrelated",
                "Deploy the batch worker on Tuesday nights.",
            )
            results = keyword_search(temp, "which approach keeps users logged in")
            sections = [r["section"] for r in results]
            self.assertNotIn("store:decisions/jwt-auth", sections)

    def test_document_embeddings_reuse_and_refresh(self) -> None:
        from memory_fabric.storage.index import close_quietly, sync_index
        from memory_fabric.storage.semantic import set_embedder

        query = "Which components keep sessions active?"
        options = {"MEMORY_FABRIC_SEMANTIC": "1"}
        calls: list[list[str]] = []

        def embed(texts: list[str]) -> list[list[float]]:
            calls.append(list(texts))
            return [[1.0, 0.0] for _ in texts]

        with mock.patch.dict(os.environ, options), tempfile.TemporaryDirectory() as temp:
            for key, body in (("one", "sessions active"), ("two", "hot standby")):
                _write_store_file(temp, f"notes/{key}", body)
            set_embedder(embed, model="fixture-a")
            self.assertTrue(keyword_search(temp, query))
            self.assertEqual(len(calls), 2)
            self.assertEqual(len(calls[1]), 2)

            calls.clear()
            # Simulate opening a v4 cache whose document vectors are already warm.
            conn = sync_index(temp)
            assert conn is not None
            try:
                with conn:
                    conn.execute("ALTER TABLE files DROP COLUMN evidence")
                    conn.execute("UPDATE meta SET value = '4' WHERE key = 'schema_version'")
            finally:
                close_quietly(conn)
            set_embedder(None)
            set_embedder(embed, model="fixture-a")
            self.assertTrue(keyword_search(temp, query))
            self.assertEqual(calls, [[query]])

            calls.clear()
            _write_store_file(temp, "notes/two", "updated standby")
            self.assertTrue(keyword_search(temp, query))
            self.assertEqual(len(calls), 2)
            self.assertEqual(len(calls[1]), 1)
            self.assertIn("updated standby", calls[1][0])

            calls.clear()
            set_embedder(embed, model="fixture-b")
            self.assertTrue(keyword_search(temp, query))
            self.assertEqual(len(calls[1]), 2)

            calls.clear()
            (Path(temp) / ".ai-memory/memory-store/notes/two.md").unlink()
            self.assertTrue(keyword_search(temp, query))
            self.assertEqual(calls, [[query]])
            conn = sync_index(temp)
            assert conn is not None
            try:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0], 2)
            finally:
                close_quietly(conn)

            def unavailable(_texts: list[str]) -> list[list[float]]:
                return []

            set_embedder(unavailable, model="fixture-b")
            self.assertEqual(
                keyword_search(temp, query), keyword_search(temp, query, semantic=False)
            )

    def test_corrupt_cached_embedding_is_rebuilt(self) -> None:
        from memory_fabric.storage.index import close_quietly, sync_index
        from memory_fabric.storage.semantic import set_embedder

        calls: list[int] = []

        def embed(texts: list[str]) -> list[list[float]]:
            calls.append(len(texts))
            return [[1.0, 0.0] for _ in texts]

        with (
            mock.patch.dict(os.environ, {"MEMORY_FABRIC_SEMANTIC": "1"}),
            tempfile.TemporaryDirectory() as temp,
        ):
            _write_store_file(temp, "notes/session", "sessions active")
            set_embedder(embed, model="fixture-corrupt")
            query = "sessions"
            expected = keyword_search(temp, query)
            conn = sync_index(temp)
            assert conn is not None
            try:
                with conn:
                    conn.execute("UPDATE embeddings SET vector = X'0000C07F00000000'")
            finally:
                close_quietly(conn)

            calls.clear()
            self.assertEqual(keyword_search(temp, query), expected)
            self.assertEqual(calls, [1, 1])

    def test_paraphrase_hit_with_embedder_and_exact_still_wins(self) -> None:
        from memory_fabric.storage.semantic import set_embedder

        def fake_embed(texts: list[str]) -> list[list[float]]:
            vectors: list[list[float]] = []
            for text in texts:
                lowered = text.casefold()
                # Cluster: login/session/auth paraphrases + JWT ADR body.
                if any(
                    needle in lowered
                    for needle in (
                        "logged in",
                        "jwt",
                        "session authentication",
                        "keeps users",
                    )
                ):
                    vectors.append([1.0, 0.0, 0.0])
                elif "deploy the batch" in lowered:
                    vectors.append([0.0, 1.0, 0.0])
                else:
                    vectors.append([0.0, 0.0, 1.0])
            return vectors

        set_embedder(fake_embed)
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(
                temp,
                "decisions/jwt-auth",
                "ADR: we chose JWT for session authentication tokens.",
            )
            _write_store_file(
                temp,
                "notes/unrelated",
                "Deploy the batch worker on Tuesday nights.",
            )
            _write_store_file(
                temp,
                "decisions/exact-login",
                "keeps users logged in after password check",
            )
            paraphrase = keyword_search(temp, "which approach keeps users logged in")
            sections = [r["section"] for r in paraphrase]
            self.assertIn("store:decisions/jwt-auth", sections)
            # Exact content-token file outranks paraphrase-only neighbor.
            self.assertEqual(paraphrase[0]["section"], "store:decisions/exact-login")


class MapsFirstAndRetrieveTests(unittest.TestCase):
    def test_no_query_startup_excludes_granular_store_and_commits(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "architecture/detail", "granular body should not dump")
            _write_store_file(temp, "episodic/commits/2026-08-15/abc1234", "commit capture raw")
            bundle = read_combined_context(temp, max_tokens=4000)
            store_bodies = [
                s
                for s in bundle["included_sections"]
                if s.startswith("store/") and s != "store/index"
            ]
            self.assertEqual(store_bodies, [])
            self.assertFalse(any("episodic/commits" in s for s in bundle["included_sections"]))

    def test_startup_uses_store_index_only_without_category_maps(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            memory = Path(temp) / ".ai-memory"
            store = memory / "memory-store"
            store.mkdir(parents=True)
            (store / "index.md").write_text(
                dump_frontmatter({"store_path": "index"}, "# Store index"),
                encoding="utf-8",
            )
            self.assertIn("store/index", read_combined_context(temp)["included_sections"])
            metadata = {
                "section": "architecture",
                "priority": "high",
                "last_updated": "2026-12-03T10:00:00-03:00",
                "summary_hash": "internal-checksum",
            }
            path = memory / "architecture.md"
            original = dump_frontmatter(metadata, "# Architecture")
            path.write_text(original, encoding="utf-8")
            pack = read_combined_context(temp)
            self.assertIn("local/architecture", pack["included_sections"])
            self.assertNotIn("store/index", pack["included_sections"])
            self.assertIn("local/architecture | priority=high | updated=2026-12-03", pack["text"])
            self.assertNotIn("internal-checksum", pack["text"])
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_pack_checks_smaller_sections_after_a_section_does_not_fit(self) -> None:
        from memory_fabric.storage.context import _pack_sections

        sections = [
            {"key": f"local/{name}", "text": body, "metadata": {}}
            for name, body in [("large", "x" * 900), ("small", "Keep this.")]
        ]
        fragments: list[str] = []
        included: list[str] = []
        omitted: list[str] = []
        _pack_sections(sections, 105, 4000, fragments, included, omitted, [])
        self.assertEqual(included, ["local/small"])
        self.assertEqual(omitted, ["local/large"])

    def test_full_startup_mode_can_include_store_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "architecture/detail", "visible in full mode")
            os.environ["MEMORY_FABRIC_STARTUP_MODE"] = "full"
            try:
                bundle = read_combined_context(temp, max_tokens=20000)
            finally:
                os.environ.pop("MEMORY_FABRIC_STARTUP_MODE", None)
            self.assertTrue(
                any(s.startswith("store/architecture/detail") for s in bundle["included_sections"])
            )

    def test_deleting_index_does_not_change_query_hits(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "decisions/jwt-auth", "we chose jwt for service auth")
            first = read_combined_context(temp, max_tokens=4000, query="jwt auth")
            delete_index(temp)
            second = read_combined_context(temp, max_tokens=4000, query="jwt auth")
            self.assertIn("store/decisions/jwt-auth", first["included_sections"])
            self.assertIn("store/decisions/jwt-auth", second["included_sections"])

    def test_context_for_task_includes_relevant_adr(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(
                temp,
                "decisions/merge-by-cpf",
                "We chose MERGE-by-CPF because the cadastro key is the citizen CPF.",
                priority="high",
                title="MERGE-by-CPF",
            )
            _write_store_file(temp, "episodic/noise", "unrelated daily notes " * 50)
            pack = context_for_task(temp, "why did we choose MERGE-by-CPF?")
            self.assertIn("store/decisions/merge-by-cpf", pack["included_sections"])
            self.assertIn("MERGE-by-CPF", pack["text"])
            self.assertLessEqual(pack["estimated_tokens"], pack["token_budget"])


class SummaryAndVerifyTests(unittest.TestCase):
    def test_write_rejects_generic_contexto_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/foo",
                "# Heading\n\nWe picked SQLite for the frontmatter index so ranking needs no extra dependency.",
                title="Contexto",
            )
            text = (Path(temp) / ".ai-memory" / "memory-store" / "decisions" / "foo.md").read_text(
                encoding="utf-8"
            )
            self.assertNotIn("summary: Contexto", text)
            self.assertNotIn('summary: "Contexto"', text)

    def test_repo_citation_is_skipped_not_broken(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/sister",
                "Depends on the sister repo.",
                title="Sister repo citation",
                evidence=["repo:agregacao/src/foo.py"],
            )
            result = verify_evidence(temp, mark_broken=False)
            self.assertTrue(result["ok"])
            self.assertEqual(result["broken"], [])
            self.assertTrue(result["skipped"])

    def test_write_regenerates_category_map(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "architecture/new-fact",
                "A concrete architecture fact about the read path.",
                title="Read path fact",
            )
            arch = Path(temp) / ".ai-memory" / "architecture.md"
            self.assertTrue(arch.exists())
            self.assertIn("architecture/new-fact", arch.read_text(encoding="utf-8"))


class FailureAndReviewTests(unittest.TestCase):
    def test_integrity_error_collapses_across_languages(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            first = write_failure_memory(
                temp,
                "IntegrityError: UNIQUE constraint failed at site A",
                "Add a get-or-create.",
            )
            second = write_failure_memory(
                temp,
                "IntegrityError: falha na restrição UNIQUE no site B",
                "Use get-or-create.",
            )
            self.assertEqual(Path(first["path"]).name, Path(second["path"]).name)
            text = Path(second["path"]).read_text(encoding="utf-8")
            self.assertIn("occurrences: 2", text)

    def test_review_list_and_promote(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            dest = Path(temp) / ".ai-memory" / "memory-store" / "episodic" / "commits"
            dest.mkdir(parents=True, exist_ok=True)
            write_memory_store(
                temp,
                "episodic/commits/abc1234",
                "### commit `abc1234` — feat: add auth\n\n- source: passive-capture\n",
                title="Commit abc1234 — feat: add auth",
                tags=["episodic", "passive-capture", "needs-review"],
                priority="low",
            )
            listed = list_pending_reviews(temp)
            self.assertGreaterEqual(listed["total"], 1)
            paths = [e["store_path"] for e in listed["entries"]]
            self.assertIn("episodic/commits/abc1234", paths)
            promote_review(temp, "episodic/commits/abc1234", "architecture/auth")
            dest_text = (
                Path(temp) / ".ai-memory" / "memory-store" / "architecture" / "auth.md"
            ).read_text(encoding="utf-8")
            self.assertIn("promoted_from", dest_text)
            listed_after = list_pending_reviews(temp)
            self.assertNotIn(
                "episodic/commits/abc1234",
                [e["store_path"] for e in listed_after["entries"]],
            )
            drop_review(temp, "architecture/auth")  # not pending; just ensure no crash


class HookGuardTests(unittest.TestCase):
    def test_denies_write_into_memory_store(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            target = str(Path(temp) / ".ai-memory" / "memory-store" / "architecture" / "x.md")
            decision = evaluate_hook_payload(
                temp, {"tool_name": "Write", "tool_input": {"path": target}}
            )
            self.assertEqual(decision["permission"], "deny")
            self.assertIn("write_memory_store_tool", decision["agent_message"])

    def test_allows_steering_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            target = str(Path(temp) / ".ai-memory" / "framework-rules.md")
            decision = evaluate_hook_payload(
                temp, {"tool_name": "Write", "tool_input": {"path": target}}
            )
            self.assertEqual(decision["permission"], "allow")

    def test_fail_open_on_garbage_stdin(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            code, payload = run_hook_guard(temp, stdin_text="not-json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(payload)["permission"], "allow")


class SentenceProbeTests(unittest.TestCase):
    def test_cached_bodies_match_scan_after_edits_and_deletions(self) -> None:
        from memory_fabric.eval._retrieval_probe import _probe_store_bodies
        from memory_fabric.paths import memory_store_dir
        from memory_fabric.storage.index import close_quietly, load_store_bodies, sync_index

        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            store = memory_store_dir(temp)
            path = store / "frontend" / "zones.md"

            def indexed_store_bodies() -> list[tuple[Path, str]] | None:
                conn = sync_index(temp)
                assert conn is not None
                try:
                    return load_store_bodies(conn, store.parent)
                finally:
                    close_quietly(conn)

            _write_store_file(temp, "frontend/zones", "dashboard\n\nfilter\n")
            _write_store_file(temp, "reviews/legacy", "Draft proposal.\n")
            self.assertEqual(indexed_store_bodies(), list(_probe_store_bodies(store)))
            _write_store_file(temp, "frontend/zones", "cadastro\n\nconciliação\n")
            self.assertEqual(indexed_store_bodies(), list(_probe_store_bodies(store)))
            path.unlink()
            self.assertEqual(indexed_store_bodies(), [])

    def test_adjacency_respects_accents_punctuation_and_line_breaks(self) -> None:
        from memory_fabric.eval.memory_quality import _adjacent_word_pairs
        from memory_fabric.storage.ranking import fold_text

        text = fold_text("Seção\timportação\nimportação, cadastro\ncadastro\nseção")
        self.assertEqual(
            _adjacent_word_pairs(text, {"secao", "importacao", "cadastro"}),
            {("secao", "importacao")},
        )

    def test_words_on_separate_lines_pass(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "frontend/zones", "dashboard\n\nfilter\n\nzones\n")
            category = _evaluate_retrieval_quality(temp)
            probe = next(
                check for check in category["checks"] if check["id"] == "sentence_search_probe"
            )
            self.assertEqual(probe["status"], "pass", probe["message"])

    def test_empty_search_fails_the_probe(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(temp, "frontend/zones", "dashboard\n\nfilter\n\nzones\n")
            with mock.patch("memory_fabric.storage.search.keyword_search", return_value=[]):
                category = _evaluate_retrieval_quality(temp)
            probe = next(
                check for check in category["checks"] if check["id"] == "sentence_search_probe"
            )
            self.assertEqual(probe["status"], "fail")
            self.assertIn("Sentence search missed", probe["message"])


class QueryPackShareTests(unittest.TestCase):
    def test_many_medium_high_notes_are_included(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            for i in range(12):
                _write_store_file(
                    temp,
                    f"architecture/topic-{i}",
                    f"architecture topic marker unique-{i} " + ("detail " * 40),
                    priority="high",
                    title=f"Topic {i} stays open",
                )
            bundle = read_combined_context(temp, max_tokens=4000, query="architecture topic marker")
            included = [
                section
                for section in bundle["included_sections"]
                if section.startswith("store/architecture/topic-")
            ]
            self.assertGreater(len(included), 5)
            self.assertLessEqual(bundle["estimated_tokens"], bundle["token_budget"])

    def test_query_pack_journal_stays_under_a_quarter(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            _write_store_file(
                temp,
                "episodic/giant-journal",
                "marker " * 8000,
                priority="high",
                title="Giant journal",
            )
            for i in range(8):
                _write_store_file(
                    temp,
                    f"architecture/topic-{i}",
                    f"marker architecture topic {i}",
                    priority="high",
                    title=f"Topic {i} stays open",
                )
            bundle = read_combined_context(temp, max_tokens=4000, query="marker architecture")
            self.assertLessEqual(bundle["estimated_tokens"], bundle["token_budget"])
            journal_caps = [
                warning
                for warning in bundle["warnings"]
                if "episodic/giant-journal" in warning and "share cap" in warning
            ]
            self.assertTrue(journal_caps, bundle["warnings"])
            cap = int(journal_caps[0].split("(")[-1].split(" ")[0])
            self.assertLess(cap, 1000)
            included = [
                section
                for section in bundle["included_sections"]
                if section.startswith("store/architecture/topic-")
            ]
            self.assertGreater(len(included), 5)


class SkipDumpAndCursorInstallTests(unittest.TestCase):
    def test_skip_startup_dump_env(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            os.environ["MEMORY_FABRIC_SKIP_STARTUP_DUMP"] = "1"
            try:
                bundle = read_combined_context(temp)
            finally:
                os.environ.pop("MEMORY_FABRIC_SKIP_STARTUP_DUMP", None)
            self.assertIn("Skipping a second dump", bundle["text"])
            self.assertTrue(any("Skipped full startup dump" in w for w in bundle["warnings"]))

    def test_cursor_hooks_install(self) -> None:
        from memory_fabric.client_hooks import _cursor_hook_is_managed, install_hooks

        with tempfile.TemporaryDirectory() as temp:
            result = install_hooks(temp, "cursor")
            self.assertTrue(result["ok"])
            self.assertTrue(result["supported"])
            path = Path(temp) / ".cursor" / "hooks.json"
            config = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(config["version"], 1)
            hooks = config["hooks"]
            self.assertIn("sessionStart", hooks)
            self.assertIn("stop", hooks)
            stop_cmd = hooks["stop"][0]["command"]
            self.assertTrue(_cursor_hook_is_managed(hooks["stop"][0], "cursor-stop"))
            self.assertNotIn("|| true", stop_cmd)
            self.assertNotIn("# memory-fabric-managed", stop_cmd)
            self.assertIn("preToolUse", hooks)
            self.assertIn("beforeReadFile", hooks)
            self.assertIn("preCompact", hooks)
            self.assertEqual(hooks["stop"][0]["loop_limit"], 5)
            self.assertTrue(_cursor_hook_is_managed(hooks["preToolUse"][0], "cursor-guard"))


if __name__ == "__main__":
    unittest.main()
