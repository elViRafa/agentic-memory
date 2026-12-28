"""Run against each installed build with the same ripgrep on PATH."""

import os
import shutil
import statistics
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from memory_fabric.storage import index, keyword_search, write_memory_store


def measure(cwd: str, size: int, query: str) -> None:
    samples = []
    for _ in range(6):
        start = time.perf_counter()
        hits = keyword_search(cwd, query, 5, semantic=False)
        samples.append((time.perf_counter() - start) * 1000)
    print(size, query, round(statistics.median(samples[1:]), 1), len(hits), flush=True)


def main() -> None:
    if not shutil.which("rg"):
        raise SystemExit("Install ripgrep to measure the rg fallback.")
    with tempfile.TemporaryDirectory() as root:
        cwd = str(Path(root) / "project")
        Path(cwd).mkdir()
        settings = {
            "MEMORY_FABRIC_HOME": str(Path(root) / "home"),
            "MEMORY_FABRIC_DIARY": "0",
            "MEMORY_FABRIC_MAP_AUTOREGEN": "0",
            "MEMORY_FABRIC_SEMANTIC": "0",
        }
        with patch.dict(os.environ, settings), patch.object(index, "sync_index", return_value=None):
            for i in range(1000):
                body = (
                    ("divisao " if i == 1 else "")
                    + ("Divisão por transação. " if i == 0 else "")
                    + ("região " if i % 3 == 0 else "")
                    + "Status network delivery detail. " * 16
                )
                write_memory_store(cwd, f"notes/item{i}", body)
                if i in (49, 999):
                    for query in (
                        "divisao transacao",
                        "region absent",
                        "network delivery",
                        "regiao transacao",
                        "a" * 43,
                    ):
                        measure(cwd, i + 1, query)


if __name__ == "__main__":
    main()
