from ingestion.dedupe import dedupe_with_metrics, similarity_score


def test_similarity_score_detects_near_duplicates() -> None:
    a = {
        "title": "Senior Data Engineer",
        "company": "Acme Inc",
        "description": "Build ETL pipelines with Python and Spark",
    }
    b = {
        "title": "Sr. Data Engineer",
        "company": "Acme Incorporated",
        "description": "Build data pipelines using Python & Spark",
    }

    assert similarity_score(a, b) >= 0.72


def test_dedupe_with_metrics_uses_similarity_and_counts_duplicates() -> None:
    postings = [
        {
            "raw_id": "1",
            "source": "adzuna",
            "title": "Senior Data Engineer",
            "company": "Acme Inc",
            "description": "Build ETL pipelines with Python and Spark",
        },
        {
            "raw_id": "abc",
            "source": "remoteok",
            "title": "Sr. Data Engineer",
            "company": "Acme Incorporated",
            "description": "Build data pipelines using Python & Spark",
        },
        {
            "raw_id": "2",
            "source": "remoteok",
            "title": "Machine Learning Engineer",
            "company": "Globex",
            "description": "Productionize ML systems",
        },
    ]

    unique_rows, duplicate_count = dedupe_with_metrics(postings, similarity_threshold=0.72)

    assert len(unique_rows) == 2
    assert duplicate_count == 1
