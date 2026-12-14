from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

from rag.embedder import EMBEDDING_DIM, Embedder, get_embedder, to_vector_literal


def build_document_text(title: str, company: str, location: str, skills: list[str], description: str) -> str:
    parts = [title, company, location]
    if skills:
        parts.append("Skills: " + ", ".join(skills))
    parts.append(description)
    return "\n".join(p for p in parts if p)


def _connect() -> Any:
    import psycopg2

    load_dotenv()
    return psycopg2.connect(os.environ["DATABASE_URL"])


def embed_documents(limit: int = 1000, embedder: Embedder | None = None) -> int:
    """Embed postings that have no embedding for the current model yet. Returns rows written."""
    embedder = embedder or get_embedder()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS posting_embeddings (
                raw_posting_id BIGINT NOT NULL REFERENCES raw_postings(id),
                model TEXT NOT NULL,
                content TEXT NOT NULL,
                embedding vector({EMBEDDING_DIM}) NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (raw_posting_id, model)
            );
            """
        )
        cur.execute(
            """
            SELECT rp.id, rp.title, rp.company, rp.location, rp.description,
                   (SELECT ps.extracted_payload -> 'skills'
                    FROM postings_structured ps
                    WHERE ps.raw_posting_id = rp.id AND ps.status = 'succeeded'
                    ORDER BY ps.created_at DESC LIMIT 1)
            FROM raw_postings rp
            WHERE NOT EXISTS (
                SELECT 1 FROM posting_embeddings pe WHERE pe.raw_posting_id = rp.id AND pe.model = %s
            )
            ORDER BY rp.ingested_at DESC
            LIMIT %s;
            """,
            (embedder.name, limit),
        )
        rows = cur.fetchall()
        for raw_id, title, company, location, description, skills in rows:
            text = build_document_text(title, company, location, list(skills or []), description)
            cur.execute(
                """
                INSERT INTO posting_embeddings (raw_posting_id, model, content, embedding)
                VALUES (%s, %s, %s, %s::vector)
                ON CONFLICT (raw_posting_id, model) DO NOTHING;
                """,
                (raw_id, embedder.name, text, to_vector_literal(embedder.embed(text))),
            )
    return len(rows)


if __name__ == "__main__":
    print(f"embedded {embed_documents()} postings")
