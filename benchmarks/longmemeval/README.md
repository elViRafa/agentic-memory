# LongMemEval-S retrieval baseline

This benchmark measures how well Memory Fabric's indexed keyword search ranks
evidence sessions from the official cleaned LongMemEval-S histories. Each question
gets a fresh store populated through `write_memory_store`. Notes contain the dated
user and assistant transcript. Session IDs and evidence labels stay outside the
index. The runner uses an empty global memory home and disables the Field Diary,
map regeneration, and semantic retrieval.

The score uses the released `answer_session_ids`. Recall-any is the fraction of
questions where at least one evidence session appears in the top *k*. Recall-all
requires every evidence session. nDCG rewards higher ranks for evidence sessions.
Repeated session IDs occupy one rank, based on their highest-ranked occurrence.
Abstention and unlabeled cases are counted separately. The upstream reference
retriever builds its input from user turns and derives its targets from turn
labels, so compare runs with matching settings. [Dataset format](https://github.com/xiaowu0162/LongMemEval#-dataset-format) · [Reference retriever](https://github.com/xiaowu0162/LongMemEval/blob/main/src/retrieval/run_retrieval.py)

## Reproduce from the repository root

Use Python 3.11 or newer, Git, and curl. The retrieval run uses the local source
and the Python standard library. The dataset is MIT-licensed and roughly 277 MB.
The runner verifies its SHA-256 before loading it. [Pinned dataset revision](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/commit/98d7416c24c778c2fee6e6f3006e7a073259d48f)

```powershell
New-Item -ItemType Directory -Force scratch/longmemeval-s | Out-Null
curl.exe --fail --location --output scratch/longmemeval-s/longmemeval_s_cleaned.json https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/98d7416c24c778c2fee6e6f3006e7a073259d48f/longmemeval_s_cleaned.json
python benchmarks/longmemeval/run.py --dataset scratch/longmemeval-s/longmemeval_s_cleaned.json --output-dir scratch/longmemeval-s/full
```

For a 10-case smoke run, use `--output-dir scratch/longmemeval-s/smoke --limit 10`.
Each run writes `questions.jsonl` with ranked and evidence session IDs,
`report.json` with settings, provenance, counts and scores, and `report.md` with
the results table and the exact command. These scores cover retrieval only.
