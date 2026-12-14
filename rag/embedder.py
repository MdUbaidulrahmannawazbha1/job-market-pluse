from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Protocol

EMBEDDING_DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9+#.]+")


class Embedder(Protocol):
    name: str

    def embed(self, text: str) -> list[float]:
        ...


class HashingEmbedder:
    """Dependency-free bag-of-words embedder using signed feature hashing.

    Deterministic, offline, no model download. Captures lexical overlap (skills, titles),
    not deep semantics; swap in sentence-transformers via EMBEDDING_BACKEND for that.
    """

    name = "hashing-384"

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = _TOKEN_RE.findall(text.lower())
        for token in tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]:
            digest = hashlib.md5(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[index] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec


class SentenceTransformerEmbedder:
    name = "all-MiniLM-L6-v2"  # 384 dimensions, matches the table definition

    def __init__(self) -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

    def embed(self, text: str) -> list[float]:
        return [float(x) for x in self._model.encode(text, normalize_embeddings=True)]


def get_embedder() -> Embedder:
    backend = os.getenv("EMBEDDING_BACKEND", "hashing").lower()
    if backend == "sentence-transformers":
        return SentenceTransformerEmbedder()
    return HashingEmbedder()


def to_vector_literal(vec: list[float]) -> str:
    """pgvector text input format."""
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))  # vectors are L2-normalised
