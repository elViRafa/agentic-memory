"""Optional local semantic ranking for keyword search.

Absent the ``memory-fabric[semantic]`` extra (or when
``MEMORY_FABRIC_SEMANTIC=0``), every helper here reports unavailable and
search stays lexical. Tests inject a backend via ``set_embedder`` so CI
never downloads a model.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable, Sequence
from functools import lru_cache
from uuid import uuid4

# embed_texts(texts) returns one vector per text, or an empty list on failure.
Embedder = Callable[[Sequence[str]], list[list[float]]]

_DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
_embedder: Embedder | None = None
_embedder_key = ""


def set_embedder(embedder: Embedder | None, *, model: str | None = None) -> None:
    """Install a process-local backend. Supply a stable model name to reuse its cache."""
    global _embedder, _embedder_key
    _embedder = embedder
    _embedder_key = f"custom:{model or uuid4().hex}" if embedder is not None else ""


def _fastembed_name() -> str:
    return os.environ.get("MEMORY_FABRIC_EMBED_MODEL") or _DEFAULT_MODEL


def embedding_model_key() -> str:
    """Namespace the persistent cache by backend and model."""
    return _embedder_key or f"fastembed:{_fastembed_name()}"


def semantic_available() -> bool:
    return _embedder is not None or _load_fastembed(_fastembed_name()) is not None


def embed_texts(texts: Sequence[str]) -> list[list[float]]:
    """Return finite, same-dimension vectors, or an empty list on failure."""
    if not texts:
        return []
    try:
        if _embedder is not None:
            raw = _embedder(texts)
        elif (model := _load_fastembed(_fastembed_name())) is not None:
            raw = list(model.embed(list(texts)))  # type: ignore[attr-defined]
        else:
            return []
        vectors = [list(map(float, row)) for row in raw]
        if len(vectors) != len(texts) or not vectors[0]:
            return []
        dim = len(vectors[0])
        if all(
            len(row) == dim and all(math.isfinite(x) and abs(x) <= 3.4028235e38 for x in row)
            for row in vectors
        ):
            return vectors
    except Exception:  # noqa: BLE001 - semantic is best-effort.
        return []
    return []


def _sum_products(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


# Python 3.12+ has a native dot product. Keep the same calculation on 3.11.
_dot_product: Callable[[Sequence[float], Sequence[float]], float] = getattr(
    math, "sumprod", _sum_products
)


def cosine_similarity(
    a: Sequence[float],
    b: Sequence[float],
    *,
    a_norm: float | None = None,
    b_norm: float | None = None,
) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    scale = (math.hypot(*a) if a_norm is None else a_norm) * (
        math.hypot(*b) if b_norm is None else b_norm
    )
    return _dot_product(a, b) / scale if scale > 0.0 else 0.0


def blend_scores(
    lexical: float,
    cosine: float,
    *,
    lexical_weight: float = 0.7,
) -> float:
    """Blend a BM25-ish score with cosine in ``[0, 1]``.

    Cosine is clamped to ``[0, 1]``. Lexical is min-max normalized only when
    the caller already placed scores on a comparable scale; here we treat a
    non-positive lexical as pure cosine (paraphrase miss) and otherwise keep
    lexical dominant via ``lexical_weight``.
    """
    cos = max(0.0, min(1.0, cosine))
    if lexical <= 0:
        return cos
    weight = max(0.0, min(1.0, lexical_weight))
    # Scale cosine into the lexical magnitude so a 0.9 cosine cannot bury a
    # strong BM25 hit when lexical_weight is high.
    return weight * lexical + (1.0 - weight) * (cos * max(lexical, 1.0))


@lru_cache(maxsize=1)
def _load_fastembed(model_name: str) -> object | None:
    try:
        from fastembed import TextEmbedding  # type: ignore[import-not-found]

        return TextEmbedding(model_name=model_name)
    except Exception:  # noqa: BLE001 - optional dependency may fail to import or initialize.
        return None
