"""Bilingual acceptance tests use only disposable projects."""

import asyncio
import csv
import json
import os
import shutil
import unicodedata
from pathlib import Path

import pytest
from test_mcp_contract import mcp_session, structured
from test_recall_delivery import _note

from memory_fabric import server
from memory_fabric.cli import main
from memory_fabric.eval._fixture_writer import write_retrieval_fixture
from memory_fabric.eval._retrieval_checks import _evaluate_retrieval_quality
from memory_fabric.paths import local_memory_dir
from memory_fabric.storage import context_for_task, keyword_search, write_memory_store
from memory_fabric.storage.semantic import set_embedder
from memory_fabric.storage.verify import verify_evidence


@pytest.mark.skipif(not shutil.which("rg"), reason="requires ripgrep")
@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_unaccented_query_with_literal_distractor(tmp_path, monkeypatch, form):
    monkeypatch.setattr("memory_fabric.storage.index.sync_index", lambda cwd: None)
    cwd = str(tmp_path)
    body = unicodedata.normalize(form, "Divisão por transação.")
    write_memory_store(cwd, "notes/ledger", body)
    write_memory_store(cwd, "notes/noise", "transacao")
    query = "divisao transacao"
    assert body in context_for_task(cwd, query)["text"]
    hits = keyword_search(cwd, query)
    assert [(h.get("store_path"), h["backend"]) for h in hits] == [("notes/ledger", "ripgrep")]


with Path(__file__).with_name("bilingual.csv").open(encoding="utf-8") as stream:
    CASES = list(csv.DictReader(stream))
PROJECTS = sorted({row["project"] for row in CASES})
BUDGETS = (700, 900, 4000)
LANGUAGES = ("en", "pt")


@pytest.fixture(autouse=True)
def isolate_corpus(monkeypatch, tmp_path):
    assert Path(os.environ["MEMORY_FABRIC_HOME"]) == tmp_path / "memory-fabric-home"
    assert os.environ["MEMORY_FABRIC_DIARY"] == "0"
    monkeypatch.setenv("MEMORY_FABRIC_MAP_AUTOREGEN", "0")
    monkeypatch.setenv("MEMORY_FABRIC_SEMANTIC", "0")
    monkeypatch.setenv("MEMORY_FABRIC_FILE_SHARE_CAP", "0.25")


def populate(root, project, aliases, *, packet=False):
    root.mkdir()
    cwd = str(root.resolve())
    rows = [r for r in CASES if r["project"] == project]
    # Rank against competing notes, including more than a page of partial matches.
    if project == "Controle-gastos":
        for topic in ("fees", "refunds", "imports", "dates", "accounts", "totals"):
            write_memory_store(
                cwd, f"archive/{topic}", f"Transaction categories for {topic}.", priority="low"
            )
    fixture = "cases:\n"
    for row in rows:
        tags = [row["alias"]] if aliases else []
        if aliases and packet and row["target"] in EXTRA_TAGS:
            tags.append(EXTRA_TAGS[row["target"]])
        write_memory_store(cwd, row["target"], row["body"], tags=tags)
        for lang in LANGUAGES:
            fixture += f"  - query: {row[lang]}\n    k: 5\n    expected_store_paths:\n      - {row['target']}\n"
    # A broken citation must stay ineligible even with stronger lexical overlap.
    if project == "notification-droid":
        write_memory_store(
            cwd,
            "architecture/approved-pix-alerts",
            "OBSOLETE " + rows[0]["en"] + " " + rows[0]["pt"],
            evidence=["missing.kt"],
        )
        assert verify_evidence(cwd)["coverage"]["broken"] == 1
    write_memory_store(cwd, "notes/noise", "CSV export and unrelated payment settings.")
    assert write_retrieval_fixture(cwd, fixture)["case_count"] == 2 * len(rows)
    return cwd, rows


def measure(cwd, row, lang, backend):
    query = row[lang]
    key = row["target"]
    hits = keyword_search(cwd, query, max_results=5, semantic=False)
    assert all(h["backend"] == backend for h in hits)
    rank = next(
        (i for i, h in enumerate(hits, 1) if h.get("store_path") == key and h["cwd"] == cwd), 0
    )
    assert all(h.get("store_path") != "architecture/approved-pix-alerts" for h in hits)
    sent = []
    for budget in BUDGETS:
        pack = context_for_task(cwd, query, max_tokens=budget)
        assert pack["pack_stats"]["index_used"] == (backend == "index")
        assert pack["estimated_tokens"] <= budget
        assert "OBSOLETE" not in pack["text"]
        sent.append(
            pack["retrieval_status"] == "matched"
            and pack["store_references"].get("store/" + key) == {"cwd": cwd, "store_path": key}
            and row["body"] in pack["text"]
        )
    return rank, *sent


def select_backend(monkeypatch, backend):
    if backend != "index":
        monkeypatch.setattr("memory_fabric.storage.index.sync_index", lambda cwd: None)
        if backend == "python":
            monkeypatch.setattr("shutil.which", lambda name: None)
        elif not shutil.which("rg"):
            pytest.skip("requires ripgrep")


@pytest.mark.parametrize("backend", ["index", "python", "ripgrep"])
def test_scorecard(tmp_path, monkeypatch, backend):
    select_backend(monkeypatch, backend)
    assert len(PROJECTS) == 6
    for aliases in (False, True):
        totals = {lang: [0] * 4 for lang in LANGUAGES}
        for project in PROJECTS:
            cwd, rows = populate(tmp_path / f"{project}-{aliases}", project, aliases)
            if project in {"notification-droid", "irglobal-app", "app-calculo-ativos-exterior"}:
                assert len({row["target"] for row in rows}) >= 5
            for row in rows:
                for lang in LANGUAGES:
                    result = measure(cwd, row, lang, backend)
                    print(backend, aliases, project, row["target"], lang, *result)
                    for i, value in enumerate(result):
                        totals[lang][i] += bool(value)
                    if aliases:
                        assert all(result), (row, lang, result)
            for negative in (
                "Where are glacier samples stored?",
                "Onde ficam as amostras glaciais?",
                "UNKNOWN_PARSER_71",
            ):
                assert keyword_search(cwd, negative) == []
                assert context_for_task(cwd, negative)["retrieval_status"] == "no_match"
            if aliases and backend == "index":
                checks = _evaluate_retrieval_quality(cwd)["checks"]
                assert sum(
                    c["id"].startswith("retrieval_case_") and c["status"] == "pass" for c in checks
                ) == 2 * len(rows)
        print("TOTAL", backend, aliases, totals)


def test_mixed_language_and_repository_scope(tmp_path):
    cwd, rows = populate(tmp_path / "local", "Controle-gastos", True)
    other = str((tmp_path / "linked").resolve())
    key = rows[0]["target"]
    write_memory_store(other, key, "REMOTE split por categorias.", tags=["dividir-transacao"])
    (local_memory_dir(cwd) / "config.toml").write_text(
        'related_repos = ["../linked"]', encoding="utf8"
    )
    for query in (
        "Como dividir uma transacao?",
        "split por categorias",
        "FIN-06",
        "categorias transação",
    ):
        hits = keyword_search(cwd, query)
        assert hits[0]["store_path"] == key and all(h["cwd"] == cwd for h in hits)
        pack = context_for_task(cwd, query)
        assert "FIN-06" in pack["text"] and "REMOTE" not in pack["text"]
    query = "split por categorias"
    assert {h["cwd"] for h in keyword_search(cwd, query, include_related=True)} == {cwd, other}
    pack = context_for_task(cwd, query, include_related=True)
    assert {ref["cwd"] for ref in pack["store_references"].values()} == {cwd, other}
    # Shared vocabulary alone must not invent a target.
    for query in ("categorias glaciais remotas desconhecidas", "dividir UNKNOWN_LEDGER_331"):
        assert not keyword_search(cwd, query)
        assert context_for_task(cwd, query)["retrieval_status"] == "no_match"


def test_semantic_and_lifecycle(tmp_path, monkeypatch):
    cwd = str(tmp_path)
    monkeypatch.setenv("MEMORY_FABRIC_SEMANTIC", "1")
    query = "regras de envio"
    for name, meta in (
        ("live", {}),
        ("broken", {"review_status": "broken-evidence"}),
        ("stale", {"review_status": "stale"}),
        ("old", {"superseded_by": "notes/live"}),
    ):
        _note(cwd, "notes/" + name, "Dispatch policy " + name, tags=["regras-envio"], **meta)

    def embed(texts):
        return [
            [1.0, 0.0] if "Dispatch" in t or "envio" in t or "remessa" in t else [0.0, 1.0]
            for t in texts
        ]

    set_embedder(embed)
    try:
        assert not keyword_search(cwd, "normas de remessa", semantic=False)
        assert [h["store_path"] for h in keyword_search(cwd, "normas de remessa")] == ["notes/live"]
        assert not keyword_search(cwd, "amostras glaciais")
        hits = keyword_search(cwd, query)
        assert hits[0]["store_path"] == "notes/live"
        assert {h["store_path"] for h in hits[1:]} == {"notes/stale", "notes/old"}
        assert all(h["snippet"].startswith("Historical lead") for h in hits[1:])
        pack = context_for_task(cwd, query)
        assert "Dispatch policy live" in pack["text"]
        assert "Historical lead (stale)" in pack["text"]
        assert "Dispatch policy broken" not in pack["text"]
        assert "Dispatch policy old" not in pack["text"]
    finally:
        set_embedder(None)


@pytest.mark.skipif(server.mcp is None, reason="optional MCP SDK unavailable")
def test_bilingual_cli_and_mcp(tmp_path, capsys):
    cwd, rows = populate(tmp_path / "demo", "Controle-gastos", True)
    row = rows[0]
    query = row["pt"]
    args = ["--cwd", cwd]
    assert main([*args, "--json", "retrieve", query]) == 0
    pack = json.loads(capsys.readouterr().out)
    assert pack["retrieval_status"] == "matched"
    assert main([*args, "retrieve", query]) == 0
    assert row["body"] in capsys.readouterr().out
    assert main([*args, "--json", "retrieve", "amostras glaciais"]) == 0
    assert json.loads(capsys.readouterr().out)["retrieval_status"] == "no_match"

    async def check():
        async with mcp_session() as client:
            params = {"cwd": cwd, "query": query}
            hit = structured(await client.call_tool("keyword_search_tool", params))["result"][0]
            task = structured(
                await client.call_tool("context_for_task_tool", {**params, "max_tokens": 700})
            )
            key = "store/" + row["target"]
            assert (
                task["store_references"][key]
                == pack["store_references"][key]
                == {"cwd": hit["cwd"], "store_path": hit["store_path"]}
            )
            assert row["body"] in task["text"]

    asyncio.run(check())


def test_ambiguous_vocabulary_needs_a_qualifier(tmp_path):
    cwd = str(tmp_path)
    for name, tag in (("cost", "saldo-custo"), ("cash", "saldo-caixa")):
        write_memory_store(cwd, "notes/" + name, "Balance " + name, tags=[tag])
    assert {h["store_path"] for h in keyword_search(cwd, "saldo")} == {"notes/cost", "notes/cash"}
    for query in ("saldo de caixa", "cash saldo"):
        assert [h["store_path"] for h in keyword_search(cwd, query)] == ["notes/cash"]
        assert list(context_for_task(cwd, query)["store_references"]) == ["store/notes/cash"]


# These three additional tags distinguish the review packet from the original CSV.
EXTRA_TAGS = {
    "architecture/budgets": "avisos-orcamento-mensal",
    "architecture/notice": "aviso-saldo-dinheiro",
    "decisions/balance": "saldo-ausente-declaracao",
}


@pytest.mark.parametrize("backend", ["index", "python", "ripgrep"])
def test_holdout(tmp_path, monkeypatch, backend):
    select_backend(monkeypatch, backend)
    with Path(__file__).with_name("bilingual_holdout.csv").open(encoding="utf8") as stream:
        probes = list(csv.DictReader(stream))
    assert len(probes) == 57
    assert {p["project"] for p in probes} == set(PROJECTS)
    # Preserve previously delivered evidence per probe. Allow improvements.
    baseline = {}
    for tagged in (False, True):
        totals = {"en": [0] * 4, "pt": [0] * 4, "mix": [0] * 4, "amb": [0] * 4}
        for project in PROJECTS:
            cwd, rows = populate(tmp_path / f"{project}-{tagged}", project, tagged, packet=True)
            targets = {r["target"].split("/")[-1]: r for r in rows}
            for n, probe in enumerate(probes, 1):
                if probe["project"] != project:
                    continue
                query = probe["query"]
                keys = probe["expected"].split("|")
                expected = {targets[k]["target"] for k in keys if k != "-"}
                hits = keyword_search(cwd, query, max_results=5, semantic=False)
                assert all(h["backend"] == backend and h["cwd"] == cwd for h in hits)
                found = {h["store_path"] for h in hits}
                assert "architecture/approved-pix-alerts" not in found
                results = [found]
                for budget in BUDGETS:
                    pack = context_for_task(cwd, query, max_tokens=budget)
                    assert pack["estimated_tokens"] <= budget
                    assert pack["pack_stats"]["index_used"] == (backend == "index")
                    assert "OBSOLETE" not in pack["text"]
                    refs = pack["store_references"]
                    for label, ref in refs.items():
                        assert ref == {"cwd": cwd, "store_path": label.removeprefix("store/")}
                    delivered = {ref["store_path"] for ref in refs.values()}
                    if delivered:
                        assert pack["retrieval_status"] == "matched"
                    for row in rows:
                        if row["target"] in delivered:
                            assert row["body"] in pack["text"]
                    results.append(delivered)
                if expected:
                    for i, result in enumerate(results):
                        assert result <= expected
                        if tagged:
                            assert baseline[n, i] <= result
                        else:
                            baseline[n, i] = result
                        totals[probe["language"]][i] += expected <= result
                else:
                    # Known lexical collisions remain failures in the report.
                    allowed = {
                        "Como agendar um Pix recorrente?": {"architecture/current-pix-policy"},
                        "Can I import a font file?": {"decisions/ibkr-csv-import"},
                    }
                    assert all(r <= allowed.get(query, set()) for r in results), (query, results)
                print(
                    "PROBE",
                    backend,
                    int(tagged),
                    n,
                    probe["language"],
                    *(int(expected <= r if expected else not r) for r in results),
                    *(len(r - expected) for r in results),
                )
        floors = (
            {"en": 14, "pt": 12, "mix": 4, "amb": 3}
            if tagged
            else {"en": 12, "pt": 4, "mix": 3, "amb": 2}
        )
        print("HOLDOUT", backend, tagged, totals)
        for lang, minimum in floors.items():
            assert min(totals[lang]) >= minimum


@pytest.mark.skipif(not shutil.which("rg"), reason="requires ripgrep")
def test_capped_accent_expansion_preserves_literal(tmp_path, monkeypatch):
    from memory_fabric.storage import search

    monkeypatch.setattr("memory_fabric.storage.index.sync_index", lambda cwd: None)
    monkeypatch.setattr(search, "_CANDIDATE_CAP", 2)
    cwd = str(tmp_path)
    for key in ("first", "second", "third"):
        write_memory_store(cwd, "notes/" + key, "região")
    write_memory_store(cwd, "notes/target", "regiao ativo")
    scan = search._keyword_search_rg
    calls = []

    def ordered_scan(patterns, roots, cap, *, fixed=False):
        paths, capped = scan(patterns, roots, 10, fixed=fixed)
        assert not capped
        calls.append(fixed)
        # Make the adversarial traversal order independent of filesystem order.
        return sorted(paths)[:cap], len(paths) > cap

    monkeypatch.setattr(search, "_keyword_search_rg", ordered_scan)
    hits = keyword_search(cwd, "regiao ativo", max_results=1)
    assert calls == [False, True]
    assert [h["store_path"] for h in hits] == ["notes/target"]


@pytest.mark.skipif(not shutil.which("rg"), reason="requires ripgrep")
def test_rg_identifier_and_query_syntax(tmp_path, monkeypatch):
    select_backend(monkeypatch, "ripgrep")
    cwd = str(tmp_path)
    write_memory_store(cwd, "notes/target", "AÇÃO_PENDENTE")
    write_memory_store(cwd, "notes/noise", "acao pendente")
    query = unicodedata.normalize("NFD", "(ação_pendente).*|[")
    hits = keyword_search(cwd, query)
    assert [(h["store_path"], h["backend"]) for h in hits] == [("notes/target", "ripgrep")]


@pytest.mark.parametrize("backend", ["python", "ripgrep"])
def test_capped_scan_recovers_named_target_without_evicting_hits(tmp_path, monkeypatch, backend):
    from memory_fabric.storage import search

    select_backend(monkeypatch, backend)
    cwd = str(tmp_path)
    monkeypatch.setattr(search, "_CANDIDATE_CAP", 3)
    for key, body in [
        ("alpha", "regiao norte"),
        ("beta", "regiao"),
        ("gamma", "regiao"),
        ("late", "regiao"),
        ("x-regiao-norte", "---\nreview_status: broken-evidence\n---\nregiao norte"),
        ("y-regiao-norte", "---\nsuperseded_by: notes/alpha\n---\nregiao norte"),
        ("z-regiao-norte", "regiao norte"),
    ]:
        write_memory_store(cwd, "notes/" + key, body)
    scan = search._keyword_search_rg

    def ordered(patterns, roots, cap, *, fixed=False):
        paths, _ = scan(patterns, roots, 20, fixed=fixed)
        return sorted(paths)[:cap], len(paths) > cap

    monkeypatch.setattr(search, "_keyword_search_rg", ordered)
    hits = keyword_search(cwd, "região norte", max_results=2)
    assert {h["store_path"] for h in hits} == {"notes/alpha", "notes/z-regiao-norte"}
