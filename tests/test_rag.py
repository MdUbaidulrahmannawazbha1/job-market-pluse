import math

from rag.chat import build_prompt
from rag.embed import build_document_text
from rag.embedder import EMBEDDING_DIM, HashingEmbedder, cosine, to_vector_literal
from rag.eval.evaluate_rag import load_questions, topic_hit_rate
from rag.retrieve import RetrievedPosting

E = HashingEmbedder()


def test_embedding_is_deterministic_normalised_and_right_size():
    v = E.embed("Senior Python Engineer, SQL and AWS")
    assert len(v) == EMBEDDING_DIM
    assert v == E.embed("Senior Python Engineer, SQL and AWS")
    assert math.isclose(sum(x * x for x in v), 1.0, rel_tol=1e-9)
    assert E.embed("") == [0.0] * EMBEDDING_DIM


def test_related_text_scores_higher_than_unrelated():
    query = E.embed("python sql aws data engineer")
    related = E.embed("Data Engineer: python, sql, aws pipelines")
    unrelated = E.embed("Warehouse forklift operator night shift")
    assert cosine(query, related) > cosine(query, unrelated)


def test_vector_literal_format():
    assert to_vector_literal([0.5, -1.0]) == "[0.500000,-1.000000]"


def test_document_text_and_prompt_building():
    text = build_document_text("Data Engineer", "Acme", "London", ["python", "sql"], "Build pipelines.")
    assert "Skills: python, sql" in text and text.startswith("Data Engineer")
    prompt = build_prompt("What skills?", [RetrievedPosting(7, text, 0.9)])
    assert "[1] (posting 7)" in prompt and prompt.endswith("Question: What skills?")


def test_topic_hit_rate_and_question_file():
    assert topic_hit_rate(["python", "sql", "aws"], ["Python and SQL role"]) == 2 / 3
    assert topic_hit_rate([], []) == 1.0
    assert all({"question", "expected_topics"} <= q.keys() for q in load_questions())
