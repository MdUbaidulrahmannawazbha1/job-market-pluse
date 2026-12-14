from __future__ import annotations

import json
from pathlib import Path

from analytics.mlflow_tracking import log_metrics

QUESTIONS_PATH = Path(__file__).with_name("eval_questions.jsonl")


def topic_hit_rate(expected_topics: list[str], retrieved_texts: list[str]) -> float:
    """Fraction of expected topics that appear in at least one retrieved posting."""
    if not expected_topics:
        return 1.0
    haystack = "\n".join(retrieved_texts).lower()
    return sum(1 for t in expected_topics if t.lower() in haystack) / len(expected_topics)


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(k: int = 5) -> None:
    from rag.retrieve import retrieve_context

    questions = load_questions()
    rates = []
    for item in questions:
        postings = retrieve_context(item["question"], k)
        rate = topic_hit_rate(item["expected_topics"], [p.content for p in postings])
        rates.append(rate)
        print(f"{rate:.2f}  {item['question']}")
    mean_rate = sum(rates) / len(rates) if rates else 0.0
    print(f"mean topic hit rate @ {k}: {mean_rate:.3f}")
    log_metrics("rag-retrieval-eval", {"mean_topic_hit_rate": mean_rate}, {"k": k, "questions": len(questions)})


if __name__ == "__main__":
    main()
