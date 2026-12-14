from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv

from rag.embedder import Embedder, get_embedder, to_vector_literal


@dataclass(frozen=True)
class RetrievedPosting:
    raw_posting_id: int
    content: str
    similarity: float


def _connect() -> Any:
    import psycopg2

    load_dotenv()
    return psycopg2.connect(os.environ["DATABASE_URL"])


def retrieve_context(question: str, k: int = 5, embedder: Embedder | None = None) -> list[RetrievedPosting]:
    """Top-k postings by cosine similarity (pgvector `<=>` is cosine distance)."""
    embedder = embedder or get_embedder()
    vector = to_vector_literal(embedder.embed(question))
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT raw_posting_id, content, 1 - (embedding <=> %s::vector) AS similarity
            FROM posting_embeddings
            WHERE model = %s
            ORDER BY embedding <=> %s::vector
            LIMIT %s;
            """,
            (vector, embedder.name, vector, k),
        )
        return [RetrievedPosting(int(r[0]), r[1], float(r[2])) for r in cur.fetchall()]
