"""R7-3: polarity, reversal, numeric, doctor, and LLM-enrichment tests."""

from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from memory_fabric.eval.memory_quality import _contradiction_pack_hygiene_checks
from memory_fabric.frontmatter import parse_frontmatter
from memory_fabric.paths import local_memory_dir
from memory_fabric.storage import (
    detect_contradictions,
    doctor,
    initialize_memory_fabric,
    write_memory_store,
)
from memory_fabric.storage import dream as _async_dream
from memory_fabric.storage.contradictions import (
    Contradiction,
    contradiction_pack_tokens,
    detect_contradiction_messages,
    enrich_contradictions_with_llm,
    pack_contradiction_messages,
)


def dream(*args: object, **kwargs: object):
    return asyncio.run(_async_dream(*args, **kwargs))


class ContradictionPrecisionTests(unittest.TestCase):
    def test_field_false_polarity_across_categories_is_suppressed(self) -> None:
        """Architecture 'must not mount CPT' vs pretraining 'run CPT' is not an ADR clash."""
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "architecture/ask-app-rag",
                "Must not mount the CPT training volume on the serving pod. "
                "Keep inference volumes separate from CPT.",
                title="Ask App Rag",
            )
            write_memory_store(
                temp,
                "pretraining/cpt-eval-stack-pin",
                "Run CPT C-eval with the pinned Unsloth stack. CPT is required next session.",
                title="CPT Eval Stack Pin",
            )
            write_memory_store(
                temp,
                "bugs/lora-frozen-embeddings",
                "Do not use LoRA on frozen embeddings. LoRA caused the tokenizer mismatch.",
                title="LoRA Frozen Embeddings",
            )
            write_memory_store(
                temp,
                "pretraining/cpt-s6-phase0",
                "Use LoRA for CPT S6 phase0. Keep LoRA rank at 16.",
                title="CPT S6 Phase0",
            )
            # Pad the store so CPT/LORA become generic vocabulary via IDF.
            for i in range(8):
                write_memory_store(
                    temp,
                    f"pretraining/wave-{i:02d}-notes",
                    f"Wave {i} CPT notes. LoRA training notes for CPT wave {i}.",
                    title=f"Wave {i} Notes",
                )
            hits = detect_contradictions(local_memory_dir(temp))
            polarity = [h for h in hits if h.kind == "polarity"]
            evidence = " ".join(h.evidence for h in polarity)
            self.assertNotIn("cpt", evidence)
            self.assertNotIn("lora", evidence)
            # bugs vs pretraining polarity must not fire even without IDF.
            crossed = [
                h for h in polarity if ("bugs/" in h.store_path_a) != ("bugs/" in h.store_path_b)
            ]
            self.assertEqual(crossed, [])

    def test_successive_handoff_numeric_clash_is_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "pretraining/cpt-corpus-v3-s2-handoff",
                "S2 handoff. Completed 2 waves. Loss 0.45. Next is S3.",
                title="S2 Handoff",
            )
            write_memory_store(
                temp,
                "pretraining/cpt-corpus-v3-s3-handoff",
                "S3 handoff. Completed 3 waves. Loss 0.32. Next is S4.",
                title="S3 Handoff",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            numeric = [h for h in hits if h.kind == "numeric"]
            self.assertEqual(numeric, [])

    def test_pack_surface_caps_index_and_writes_report(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/prd-0008-urnas-add-pos-calc",
                "PRD 0008 adds the column urnas_add_pos_calc after the tally.",
                title="PRD 0008 add urnas_add_pos_calc",
            )
            write_memory_store(
                temp,
                "decisions/prd-0009-reverse-urnas-add-pos-calc",
                "PRD 0009 reverses PRD 0008. Do not add urnas_add_pos_calc.",
                title="PRD 0009 reverses urnas_add_pos-calc",
            )
            result = dream(temp, mode="light", apply=True)
            self.assertTrue(result["changed"] or result["warnings"])
            index = Path(temp) / ".ai-memory" / "index.md"
            metadata, _ = parse_frontmatter(index.read_text(encoding="utf-8"))
            pack = metadata.get("contradictions") or []
            self.assertLessEqual(len(pack), 5)
            report = Path(temp) / ".ai-memory" / "evals" / "contradictions.json"
            self.assertTrue(report.exists())


class ContradictionNetTests(unittest.TestCase):
    def test_numeric_conflict_still_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/cache-policy",
                "The cache TTL for TaskMaster task lists is 3600 seconds. "
                "Cache TTL applies to every TaskMaster list query.",
                title="Cache Policy",
            )
            write_memory_store(
                temp,
                "architecture/decisions/taskmaster-caching",
                "The cache TTL for TaskMaster task lists is 60 seconds by default. "
                "Cache TTL applies to every TaskMaster list query.",
                title="TaskMaster Caching",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            numeric = [h for h in hits if h.kind == "numeric"]
            self.assertTrue(numeric)
            joined = " ".join(h.message for h in numeric)
            self.assertIn("3600", joined)
            self.assertIn("60", joined)

    def test_prd_reversal_is_flagged(self) -> None:
        """Field case: urnas_add_pos_calc PRD 0008 vs PRD 0009."""
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/prd-0008-urnas-add-pos-calc",
                "PRD 0008 adds the column urnas_add_pos_calc so positions "
                "can be stored after calculation.",
                title="PRD 0008 add urnas_add_pos_calc",
            )
            write_memory_store(
                temp,
                "decisions/prd-0009-reverse-urnas-add-pos-calc",
                "PRD 0009 reverses PRD 0008. Do not add urnas_add_pos_calc; "
                "the column was withdrawn.",
                title="PRD 0009 reverses urnas_add_pos_calc",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            kinds = {h.kind for h in hits}
            self.assertTrue({"reversal", "polarity"} & kinds, f"got {hits}")
            messages = " ".join(h.message for h in hits)
            self.assertIn("prd-0008", messages)
            self.assertIn("prd-0009", messages)

    def test_polarity_on_shared_identifier(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/adopt-drf",
                "We use Django REST Framework (DRF) for every public HTTP API.",
                title="Adopt DRF",
            )
            write_memory_store(
                temp,
                "decisions/no-django-rest-framework",
                "Do not use Django REST Framework (DRF). Prefer Django views.",
                title="No DRF",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            polarity = [h for h in hits if h.kind == "polarity"]
            self.assertTrue(polarity, f"got {hits}")
            self.assertTrue(any("drf" in h.evidence.casefold() for h in polarity))

    def test_unrelated_files_are_not_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/http-timeouts",
                "External HTTP calls use a 30 second timeout with retries.",
                title="HTTP Timeouts",
            )
            write_memory_store(
                temp,
                "schemas/pagination",
                "List endpoints paginate responses at 50 items per page maximum.",
                title="Pagination",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            self.assertEqual(hits, [])

    def test_dream_surfaces_reversal_without_picking_a_winner(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/prd-0008-urnas-add-pos-calc",
                "PRD 0008 adds the column urnas_add_pos_calc after the tally.",
                title="PRD 0008 add urnas_add_pos_calc",
            )
            write_memory_store(
                temp,
                "decisions/prd-0009-reverse-urnas-add-pos-calc",
                "PRD 0009 reverses PRD 0008. Do not add urnas_add_pos_calc.",
                title="PRD 0009 reverses urnas_add_pos_calc",
            )
            result = dream(temp, mode="light", apply=True)
            hits = [w for w in result["warnings"] if "Contradiction detected" in w]
            self.assertTrue(hits, f"expected contradiction warning, got {result['warnings']}")
            eight = (
                Path(temp)
                / ".ai-memory"
                / "memory-store"
                / "decisions"
                / "prd-0008-urnas-add-pos-calc.md"
            )
            nine = (
                Path(temp)
                / ".ai-memory"
                / "memory-store"
                / "decisions"
                / "prd-0009-reverse-urnas-add-pos-calc.md"
            )
            self.assertTrue(eight.exists())
            self.assertTrue(nine.exists())

    def test_doctor_warns_on_live_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/prd-0008-urnas-add-pos-calc",
                "PRD 0008 adds the column urnas_add_pos_calc after the tally.",
                title="PRD 0008 add urnas_add_pos_calc",
            )
            write_memory_store(
                temp,
                "decisions/prd-0009-reverse-urnas-add-pos-calc",
                "PRD 0009 reverses PRD 0008. Do not add urnas_add_pos_calc.",
                title="PRD 0009 reverses urnas_add_pos-calc",
            )
            warnings = doctor(temp)["warnings"]
            self.assertTrue(
                any("Contradiction detected" in w for w in warnings),
                warnings,
            )


class ContradictionLlmTests(unittest.IsolatedAsyncioTestCase):
    async def test_enrichment_merges_llm_hits_and_survives_garbage(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/cache-policy",
                "The cache TTL for TaskMaster task lists is 3600 seconds. "
                "Cache TTL applies to every TaskMaster list query.",
                title="Cache Policy",
            )
            write_memory_store(
                temp,
                "architecture/decisions/taskmaster-caching",
                "The cache TTL for TaskMaster task lists is 60 seconds by default. "
                "Cache TTL applies to every TaskMaster list query.",
                title="TaskMaster Caching",
            )
            existing = detect_contradiction_messages(local_memory_dir(temp))

            async def fake_llm(*_args: object, **_kwargs: object) -> str:
                return '{"contradictions": ["`a` and `b`: TTL clash"]}'

            merged = await enrich_contradictions_with_llm(local_memory_dir(temp), [], fake_llm)
            self.assertTrue(any("TTL clash" in item for item in merged))
            self.assertGreaterEqual(len(merged), 1)

            async def garbage_llm(*_args: object, **_kwargs: object) -> str:
                return "not-json at all"

            unchanged = await enrich_contradictions_with_llm(
                local_memory_dir(temp), existing, garbage_llm
            )
            self.assertEqual(unchanged, existing)
            empty_on_garbage = await enrich_contradictions_with_llm(
                local_memory_dir(temp), [], garbage_llm
            )
            self.assertEqual(empty_on_garbage, [])

    async def test_enrichment_uses_the_injected_callable(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "decisions/cache-policy",
                "The cache TTL for TaskMaster task lists is 3600 seconds. "
                "Cache TTL applies to every TaskMaster list query.",
                title="Cache Policy",
            )
            write_memory_store(
                temp,
                "architecture/decisions/taskmaster-caching",
                "The cache TTL for TaskMaster task lists is 60 seconds by default. "
                "Cache TTL applies to every TaskMaster list query.",
                title="TaskMaster Caching",
            )
            spy = mock.AsyncMock(return_value='{"contradictions": []}')
            existing = detect_contradiction_messages(local_memory_dir(temp))
            await enrich_contradictions_with_llm(local_memory_dir(temp), [], spy)
            # Overlapping pair exists and is not in existing_messages, so the
            # dedicated LLM pass should fire.
            spy.assert_awaited()
            await enrich_contradictions_with_llm(local_memory_dir(temp), existing, spy)
            # Both paths already named in existing_messages → skip the extra call.
            self.assertEqual(spy.await_count, 1)


class ContradictionHeuristicUpgradeTests(unittest.TestCase):
    def test_versions_and_model_identifiers_do_not_become_numeric_claims(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "tooling/local-runtime",
                "The local workspace uses Python 3.13 and `memory-fabric[mcp]==1.7.0`.\n"
                "Sample model: `unsloth/gemma-4-E4B-it`.",
            )
            write_memory_store(
                temp,
                "tooling/build-runtime",
                "The build workspace uses Python 3.14 and `mcp==1.30.0`.\n"
                "Sample model: Gemma 4 12B.",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            self.assertEqual([h for h in hits if h.kind == "numeric"], [])

    def test_rates_and_adjacent_unrelated_numbers_have_distinct_units(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            for key, body in (
                ("measurements/rate-a", "The held-out refusal rate is 28.8%."),
                ("measurements/rate-b", "The held-out refusal rate is 27.4%."),
                ("measurements/sample", "The held-out corpus rate table | ~51.5M | ~28.8M |"),
            ):
                write_memory_store(temp, key, body)
            hits = detect_contradictions(local_memory_dir(temp))
            numeric = [h for h in hits if h.kind == "numeric"]
            self.assertEqual(len(numeric), 1, hits)
            self.assertIn("28.8 %", numeric[0].message)
            self.assertIn("27.4 %", numeric[0].message)

    def test_same_corpus_labels_can_describe_different_rates(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp, "measurements/ocr-loss", "The OCR damage audit found Bible 0% spans lost."
            )
            write_memory_store(
                temp, "measurements/training-mix", "The training mix contains Bible 3.6% of tokens."
            )
            hits = detect_contradictions(local_memory_dir(temp))
            self.assertEqual([h for h in hits if h.kind == "numeric"], [])

    def test_unrelated_numbers_in_similar_notes_are_not_numeric_hits(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "fine-tuning/note-date",
                "Fine-tuning refusal notes for the RAG probe. "
                "Dataset updated 2026-10-31. Keep the refusal eval harness.",
                title="Note Date",
            )
            write_memory_store(
                temp,
                "fine-tuning/note-port",
                "Fine-tuning refusal notes for the RAG probe. "
                "Dashboard listens on port 8080. Keep the refusal eval harness.",
                title="Note Port",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            numeric = [h for h in hits if h.kind == "numeric"]
            self.assertEqual(numeric, [])

    def test_aligned_refusal_quantities_produce_numeric_hit(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "fine-tuning/refusal-a",
                "Measure refusal 0.46 on the held-out RAG set before shipping.",
                title="Refusal A",
            )
            write_memory_store(
                temp,
                "fine-tuning/refusal-b",
                "Measure refusal 0.44 on the held-out RAG set before shipping.",
                title="Refusal B",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            numeric = [h for h in hits if h.kind == "numeric"]
            self.assertEqual(len(numeric), 1, hits)
            self.assertIn("refusal", numeric[0].evidence.casefold())

    def test_portuguese_and_english_polarity_on_lora(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "fine-tuning/pt-neg",
                "Para embeddings: não usar LoRA nos embeddings deste checkpoint.",
                title="PT Neg",
            )
            write_memory_store(
                temp,
                "fine-tuning/pt-pos",
                "Para embeddings: usar LoRA nos embeddings deste checkpoint.",
                title="PT Pos",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            polarity = [h for h in hits if h.kind == "polarity"]
            self.assertTrue(polarity, hits)
            self.assertTrue(any("lora" in h.evidence.casefold() for h in polarity))

        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "fine-tuning/en-neg",
                "For embeddings: do not use LoRA on the embeddings of this checkpoint.",
                title="EN Neg",
            )
            write_memory_store(
                temp,
                "fine-tuning/en-pos",
                "For embeddings: use LoRA on the embeddings of this checkpoint.",
                title="EN Pos",
            )
            hits_en = detect_contradictions(local_memory_dir(temp))
            polarity_en = [h for h in hits_en if h.kind == "polarity"]
            self.assertTrue(
                any(
                    "lora" in h.evidence.casefold()
                    and {"fine-tuning/en-neg", "fine-tuning/en-pos"}
                    <= {h.store_path_a, h.store_path_b}
                    for h in polarity_en
                ),
                hits_en,
            )

    def test_folder_plus_generic_lora_is_not_enough(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "fine-tuning/alpha-notes",
                "LoRA rank notes for alpha wave. Scheduler warmup is separate.",
                title="Alpha Notes",
            )
            write_memory_store(
                temp,
                "fine-tuning/beta-notes",
                "LoRA dropout notes for beta wave. Optimizer choice is separate.",
                title="Beta Notes",
            )
            for i in range(8):
                write_memory_store(
                    temp,
                    f"fine-tuning/pad-{i:02d}",
                    f"Pad {i} LoRA vocabulary filler with unrelated training chatter.",
                    title=f"Pad {i}",
                )
            hits = detect_contradictions(local_memory_dir(temp))
            between = [
                h
                for h in hits
                if {h.store_path_a, h.store_path_b}
                == {"fine-tuning/alpha-notes", "fine-tuning/beta-notes"}
            ]
            self.assertEqual(between, [], hits)

    def test_intra_file_successive_next_steps(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "fine-tuning/current-posture",
                "## 2026-10-31\n\nNext: RAG re-SFT\n\n## 2026-11-12\n\nNext: OT fine-tune\n",
                title="Current Posture",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            intra = [
                h for h in hits if h.store_path_a == h.store_path_b == "fine-tuning/current-posture"
            ]
            self.assertTrue(intra, hits)
            self.assertIn("intra-file", intra[0].message)

    def test_per_category_scan_reaches_pretraining(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            for i in range(150):
                write_memory_store(
                    temp,
                    f"fine-tuning/pad-{i:03d}",
                    "Fine-tuning schedule chatter about checkpoints and adapters.",
                    title=f"FT Pad {i}",
                )
            write_memory_store(
                temp,
                "pretraining/cpt-a",
                "We use Django REST Framework (DRF) for every CPT eval API.",
                title="CPT A",
            )
            write_memory_store(
                temp,
                "pretraining/cpt-b",
                "Do not use Django REST Framework (DRF) for CPT eval APIs.",
                title="CPT B",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            pretraining = [
                h
                for h in hits
                if "pretraining/" in h.store_path_a and "pretraining/" in h.store_path_b
            ]
            self.assertTrue(pretraining, hits)

    def test_replacement_hit_does_not_modify_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "pretraining/next-session-cpt-improve",
                "Live CPT handoff. Continue corpus cleanup next session.",
                title="CPT Improve",
            )
            target = (
                Path(temp)
                / ".ai-memory"
                / "memory-store"
                / "pretraining"
                / "next-session-cpt-improve.md"
            )
            before = target.read_text(encoding="utf-8")
            write_memory_store(
                temp,
                "pretraining/cpt-next-session-handoff",
                "Superseded pointer: start at pretraining/next-session-cpt-improve",
                title="Old CPT Handoff",
            )
            hits = detect_contradictions(local_memory_dir(temp))
            replacement = [h for h in hits if h.kind == "replacement"]
            self.assertTrue(replacement, hits)
            self.assertEqual(replacement[0].evidence, "pretraining/next-session-cpt-improve")
            after = target.read_text(encoding="utf-8")
            self.assertEqual(before, after)
            self.assertNotIn("superseded_by", after)

    def test_pair_budget_keeps_large_category_under_one_second(self) -> None:
        import time

        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            for i in range(150):
                bullets = "\n".join(
                    f"- Claim {j} for file {i} uses metric-{i}-{j} value {1000 + j}."
                    for j in range(20)
                )
                write_memory_store(
                    temp,
                    f"notes/bulk-{i:03d}",
                    bullets,
                    title=f"Bulk {i}",
                )
            started = time.perf_counter()
            hits = detect_contradictions(local_memory_dir(temp))
            elapsed = time.perf_counter() - started
            self.assertLess(elapsed, 1.0, f"scan took {elapsed:.3f}s; hits={len(hits)}")


class ContradictionPackTokenTests(unittest.TestCase):
    def test_pack_stays_under_the_eval_token_cap(self) -> None:
        long = "conflict " * 400
        hits = [
            Contradiction(f"notes/left-{i}", f"notes/right-{i}", "numeric", long + str(i))
            for i in range(5)
        ]
        messages, total = pack_contradiction_messages(hits)
        self.assertEqual(total, 5)
        self.assertLessEqual(len(messages), 5)
        self.assertLessEqual(contradiction_pack_tokens(messages), 150)

    def test_light_dream_leaves_hygiene_passing(self) -> None:
        long = "conflict " * 400
        hits = [
            Contradiction(f"notes/left-{i}", f"notes/right-{i}", "numeric", long + str(i))
            for i in range(5)
        ]
        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            with mock.patch(
                "memory_fabric.storage.finalize.detect_contradictions", return_value=hits
            ):
                dream(temp, mode="light", apply=True)
            checks = _contradiction_pack_hygiene_checks(local_memory_dir(temp))
            hygiene = [check for check in checks if check["id"] == "contradiction_pack_hygiene"]
            self.assertTrue(hygiene)
            self.assertEqual(hygiene[0]["status"], "pass", hygiene[0]["message"])

    def test_stale_index_dream_bypasses_cooldown(self) -> None:
        from memory_fabric.cli import main
        from memory_fabric.storage.lifecycle import store_index_is_stale

        with tempfile.TemporaryDirectory() as temp:
            initialize_memory_fabric(temp)
            write_memory_store(
                temp,
                "notes/indexed-fact",
                "A stored fact that the index must keep listing after a dream.",
                title="Indexed fact",
            )
            dream(temp, mode="light", apply=True)
            self.assertFalse(store_index_is_stale(temp))
            index = local_memory_dir(temp) / "memory-store" / "index.md"
            kept = [
                line
                for line in index.read_text(encoding="utf-8").splitlines()
                if "notes/indexed-fact" not in line
            ]
            index.write_text("\n".join(kept) + "\n", encoding="utf-8")
            self.assertTrue(store_index_is_stale(temp))
            skipped = dream(temp, mode="light", apply=True)
            self.assertTrue(any("Dream skipped" in warning for warning in skipped["warnings"]))
            self.assertTrue(store_index_is_stale(temp))
            import contextlib
            import io

            with contextlib.redirect_stdout(io.StringIO()):
                code = main(["--cwd", temp, "dream", "--if-index-stale"])
            self.assertEqual(code, 0)
            self.assertFalse(store_index_is_stale(temp))


if __name__ == "__main__":
    unittest.main()
