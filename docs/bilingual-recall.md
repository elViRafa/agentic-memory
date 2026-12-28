# Bilingual retrieval checks

The [scenario table](../tests/bilingual.csv) contains 21 synthetic tasks and 42 queries. Each row gives a project label, a disposable target, a short source passage, a proposed tag and two questions. The labels group examples by domain. The passages and target paths are test data. Review the target against current sources before adopting any example.

## Reproduce the scorecard

Run `python -m pytest tests/test_bilingual.py -q -s` against an installed build. Install the optional MCP dependency for the wire check and make ripgrep available for the scan checks. Pytest uses a temporary home and disables the diary. The suite creates two fresh versions of each corpus, first without tags and then with tags. It writes keyword cases through the existing YAML fixture writer. Each output row reports backend, tags enabled, project, target, language, rank (zero means absent from the first five) and three task delivery flags.

| Language | Vocabulary | Keyword top five | Task 700 | Task 900 | Task 4,000 |
|---|---|---:|---:|---:|---:|
| English | Original | 19/21 | 19/21 | 19/21 | 19/21 |
| English | Tagged | 21/21 | 21/21 | 21/21 | 21/21 |
| Portuguese | Original | 6/21 | 6/21 | 6/21 | 6/21 |
| Portuguese | Tagged | 21/21 | 21/21 | 21/21 | 21/21 |

SQLite, Python and ripgrep produced the same totals on checkpoint `57c535e` and the updated build. The gain here comes from vocabulary. The test checks the actual task API because the YAML evaluator's pack mode calls combined context. Delivery requires a matched status, the expected repository and store path, the passage itself and a pack within budget. The short passages leave ample room. The separate [budget regressions](../tests/test_read_recovery.py) exercise steering pressure and retry calculations.

## Eight audit questions

All eight questions are verbatim in the table. These are ranks in the synthetic corpus. Every ranked target reached all three packs. A dash means neither search nor task delivery found the target.

| Topic | English before → after | Portuguese before → after |
|---|---:|---:|
| Approved Pix alerts | 1 → 1 | — → 1 |
| Multiple categories | 1 → 1 | — → 1 |
| IBKR file import | 1 → 1 | 1 → 1 |
| IBKR parser | 1 → 1 | 1 → 1 |

The Pix example uses a separate synthetic policy. A second note with a deliberately broken citation and both exact questions is marked by verification and must never appear. No field successor is implied. The small corpus does not reproduce the field ranking distribution.

## Why the results change

Accent folding normalizes spelling. It cannot translate a term. The Pix question shares only one distinctive token with the English passage. The allocation question lacks a shared content pair. Both IBKR questions already share two technical terms. The same overlap rule can miss Portuguese prose queried in English.

Use a few discriminating terms in the existing tags, for example `dividir-transacao-categorias`. Hyphens produce separate tokens. Keep underscore identifiers intact. Preserve existing tags. Check both languages against the real wording since an example passage may already contain the words a real note lacks. Project tags cost maintenance but avoid global expansion and preserve the threshold, index format, lifecycle and explicit repository scope.

The separate ripgrep regression needs a literal distractor. Without it an empty scan falls back to Python, hiding the bug. A scan for `divisao transacao` previously found only the distractor and lost `Divisão por transação`. Candidate patterns now cover common Portuguese letters and decomposed marks. Folded scoring still decides eligibility. This only affects fallback searches and retains the scan cap. Regex matching may cost more than fixed strings.

## Limits and adoption

The scorecard disables semantic search. A deterministic injected embedder tests optional keyword blending, historical labels and broken evidence separately. No downloaded model or production embedding quality is measured. Three unrelated controls per corpus must stay empty. Additional tests cover ambiguity, mixed language, technical identifiers and linked repositories.

Before adoption, resolve broken citations, select an eligible target, merge reviewed cases with existing fixtures and compare both retrieval paths again. The fixture writer replaces the default fixture file. Keep unrelated cases intact. Run negative controls and all previously passing cases on an authorized copy before any rollout.
## Unseen wording

The [holdout](../tests/bilingual_holdout.csv) freezes 57 new queries and their expected outcomes before the first run. The SHA-256 of the UTF-8 CSV normalized to LF is `f7c3d82907c7367b58d9d15e7b69fc9921cc8940a01d9011eefe48ec72c78e1c`. The reviewer knew the topics and vocabulary. This is a wording holdout on the same synthetic passages, with no blind annotator or sample of production traffic. Use fresh questions for the next tuning cycle.

Each target is a unique final path component within its project. A pipe requires **both** named notes for ambiguity. A dash requires an empty result. The mixed group includes FIN-06 and IBKR CSV. The unknown identifier is a negative control. The tagged condition uses the proposed vocabulary including the three extra Portuguese tags for budgets, the balance notice and the absent balance. The original scorecard above keeps its original single tag per note.

The baseline at `57c535e` produced the same totals and failed the two dedicated accent regressions. Each row below applies separately to SQLite, forced Python and ripgrep-enabled fallback. An empty ripgrep scan can still fall through to Python. Search and task calls ran independently. Each cell shows the count without tags → with tags.

| Group | Questions | Keyword top five | Task 700 | Task 900 | Task 4,000 |
|---|---:|---:|---:|---:|---:|
| English | 21 | 12 → 14 | 12 → 14 | 12 → 14 | 12 → 14 |
| Brazilian Portuguese | 21 | 4 → 12 | 4 → 12 | 4 → 12 | 4 → 12 |
| Mixed | 4 | 3 → 4 | 3 → 4 | 3 → 4 | 3 → 4 |
| Ambiguous | 3 | 2 → 3 | 2 → 3 | 2 → 3 | 2 → 3 |
| English controls empty | 4 | 3 → 3 | 3 → 3 | 3 → 3 | 3 → 3 |
| Portuguese controls empty | 4 | 3 → 3 | 3 → 3 | 3 → 3 | 3 → 3 |

The test prints PROBE rows with backend, tag flag, one-based CSV data row, language group, four success flags in table order and four extra-result counts. It guards against losing untagged successes or adding unexpected targets. The observed counts are regression floors. They do not redefine the expected outcomes.

The short paraphrases about spending buckets and ratear a compra both missed the category note. The identifier in the mixed question helped. Even tagged, 16 of 42 paired questions missed. No extra targets appeared on positive probes. Two controls produced false positives on both paths in both conditions. Scheduling a recurring Pix matched the short-query filename anchor. Importing a font file shared two tokens with a brokerage import. Both cases remain failed controls. Keep the topical threshold and test more same-domain negatives before expanding tags. The existing tests for unrelated glacier and unknown parser queries still require empty results.

## Fallback review

Only folded word tokens enter the Portuguese expansion. The extra expressions match a predefined letter class and at most one common decomposed mark per letter. Literal forms are escaped and passed as separate arguments. Ripgrep runs without user configuration, returns NUL-delimited paths and has a five-second timeout per invocation. No matching lines enter the subprocess output. The ranker still reads eligible files and builds snippets. The normal index uses the full corpus. The fallback still limits ranked candidates to the greater of 200 and the requested result count. That limit does not bound the number of paths emitted by ripgrep.

In a 500-note experiment, 499 instances of região displaced the literal two-word target regiao ativo on all five runs of the initial expansion. The baseline and reviewed code found it five times each. When expansion overflows, a second fixed-string scan gives literal candidates priority and folded candidates fill spare slots. Traversal order still matters when literal matches alone fill the cap. The deterministic regression forces the target to be last. The separate NFC and NFD cases check the original defect with room under the cap.

Counts-only search diagnostics keep counts, lengths, timing, backend, cap and ranking metadata. They do not save query strings, snippets or file paths. Query recording requires a separate consent level. The benchmark and scorecards disable diary recording.

### Recovering named targets after overflow

The fallback still ranks at most `max(200, max_results)` candidates. When the
initial scan overflows, a multi-term query without an underscore identifier can
reuse slots that fail the same topical test used by the ranker. A second pass
over filenames looks for at least two distinct query terms after accent folding.
It orders these paths by overlap, then path, and inspects at most one additional
shortlist of the original size. Only current notes can fill those slots. Existing
topical candidates keep their places in the pool, although BM25 scores can shift
when the pool changes. No lexical threshold or semantic weight changes.

Python reuses its sorted file list for each root it already scanned. Ripgrep
still needs a filename walk when spare slots exist because a filename can
match even when the body does not. Both walks prune ignored directories,
symlinks and junctions. Ripgrep searches Markdown files only. The shortlist bound
does not limit directory size, ripgrep output or individual note length. Targets
named only in the body can still be missed, as can late matches when all slots
are topical. Keep SQLite enabled and test actual task packs separately. The task
path scans its own candidates and does not use this keyword shortlist.

## Timing the fallback

Run `python scripts/bilingual_benchmark.py` in each installed environment. The script forces index unavailability, creates disposable notes through the store API and measures complete keyword calls including process startup, fallback and ranking. Each note repeats a short English sentence 16 times. Every third note contains região, one contains the accented answer and one contains a literal distractor. Numbers below are milliseconds, median of five after one warm-up, on Windows with Python 3.14.0 and ripgrep 15.2.0. The baseline used the same environment with the search module from `57c535e`. The full test suite was also running, so treat small differences as noise. These are local observations, not latency guarantees.

| Query | 50 baseline | 50 reviewed | 1,000 baseline | 1,000 reviewed |
|---|---:|---:|---:|---:|
| divisao transacao | 71.4 | 68.5 | 128.2 | 134.3 |
| region absent | 101.2 | 86.0 | 606.5 | 643.7 |
| network delivery | 117.4 | 107.7 | 346.8 | 518.8 |
| regiao transacao | 98.1 | 75.5 | 562.4 | 410.3 |
| 43 consecutive a characters | 91.0 | 103.5 | 677.9 | 635.0 |

Only the reviewed version returned the accented answer for the first query. Broad scans like network delivery incur a second traversal at the cap, about 50% slower here. The fourth query avoids a Python scan on the reviewed version. Both empty searches still incur Python scanning. Keep the index enabled for larger stores.

## Field acceptance remains open

The prior read-only replay found four of four English targets and two of four Portuguese targets. Those are topical hits. The prior in-memory experiment on 18 mapped targets preserved 18 English successes and improved Portuguese from 5 to 15 with the original tags and then to 18 with three additions. All 14 previously passing fixtures were preserved. These numbers come from the same questions used to choose vocabulary. They do not establish field generalization.

One alert-policy citation was still missing on recheck. Current code supporting a behavior cannot establish the authoritative memory successor. The outstanding historical fixture still points to a stale note without a recorded successor. Keep both decisions with source owners. A project maintainer should preserve existing tags and approve a small term set per current note. Recheck both languages whenever the target or vocabulary changes. Use separate questions from project users and real steering costs in authorized copies. Keep the six proposed YAML files separate from active fixtures until reviewed.
