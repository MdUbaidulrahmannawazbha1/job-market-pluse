from __future__ import annotations

import os

from dotenv import load_dotenv

from rag.retrieve import RetrievedPosting, retrieve_context

SYSTEM_PROMPT = """You answer questions about the job market using ONLY the numbered job postings provided.
Cite postings like [1], [2]. If the postings do not contain the answer, say you don't have enough data.
Do not invent companies, salaries, or skills that are not in the postings."""

MAX_CHARS_PER_POSTING = 1200


def build_prompt(question: str, postings: list[RetrievedPosting]) -> str:
    context = "\n\n".join(
        f"[{i}] (posting {p.raw_posting_id})\n{p.content[:MAX_CHARS_PER_POSTING]}" for i, p in enumerate(postings, 1)
    )
    return f"Job postings:\n{context}\n\nQuestion: {question}"


def answer(question: str, k: int = 5) -> str:
    from extraction.llm_client import GroqConfig, GroqLLMClient

    load_dotenv()
    postings = retrieve_context(question, k)
    if not postings:
        return "No postings are indexed yet. Run `python -m rag.embed` first."
    client = GroqLLMClient(
        GroqConfig(api_key=os.environ["GROQ_API_KEY"], model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    )
    return client.generate_text(system_prompt=SYSTEM_PROMPT, user_prompt=build_prompt(question, postings))


def chat() -> None:
    print("Job Market Pulse chat (empty line to quit)")
    while True:
        question = input("> ").strip()
        if not question:
            break
        print(answer(question))


if __name__ == "__main__":
    chat()
