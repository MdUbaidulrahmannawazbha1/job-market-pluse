# Job Market Pulse

Job Market Pulse is a near-real-time job posting intelligence platform built incrementally across ingestion, extraction, analytics, RAG, and MLOps phases.

## Phase plan

1. **Phase 1 (implemented):** local foundation + ingestion pipeline + deduplication + raw persistence + tests + CI.
2. **Phase 2 (implemented):** Groq-based structured extraction + golden set eval + MLflow logging.
3. **Phase 3 (implemented):** warehouse/dbt models + trend features.
4. **Phase 4 (implemented):** forecasting + MLflow experiment tracking.
5. **Phase 5 (implemented):** pgvector embeddings + RAG retrieval/chat + eval.
6. **Phase 6 (implemented):** drift monitoring + retrain trigger.
7. **Phase 7 (implemented):** Streamlit dashboard + deployment + Terraform infra.

## Implemented in Phase 1

- Postgres on Docker Compose using `ankane/pgvector` image, with extension auto-enabled.
- Source clients:
  - [ingestion/adzuna_client.py](ingestion/adzuna_client.py)
  - [ingestion/remoteok_client.py](ingestion/remoteok_client.py)
- Common raw schema:
  - `title`, `company`, `description`, `location`, `posted_date`, `source`, `raw_id`.
- Similarity-based dedupe on `title + company + description` (not exact matching only).
- Prefect flow [ingestion/flows.py](ingestion/flows.py) that:
  - pulls live postings from Adzuna + RemoteOK.
  - writes deduped rows to `raw_postings`.
  - writes run metadata to `ingestion_runs` (counts, dedupe rate, failures, status).
- Data quality gates (flow fails loudly when breached):
  - null-rate threshold
  - empty-description threshold
  - duplicate-rate threshold
- Pytest coverage for normalization + similarity dedupe.
- GitHub Actions CI running tests on push/PR.

## One-command setup

Requires Python **3.11 or 3.12** (the pinned dependencies do not build on 3.13+) and Docker.

```bash
scripts/setup.sh --demo        # macOS/Linux
scripts\setup.ps1 -Demo        # Windows PowerShell
```

This creates `.venv`, installs dependencies plus dbt, copies `.env` and the dbt profile, starts Postgres, then (with `--demo`) seeds synthetic postings and runs dbt, trend features, forecasting, drift check and embeddings with no API keys. Drop the flag to skip the demo, and add keys to `.env` for real ingestion. Open the dashboard with `streamlit run dashboard/app.py`. Use `SKIP_DOCKER=1` (or `-SkipDocker`) to point at a Postgres you already run.

## Quick start (manual)

1. Create environment and install dependencies:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2. Copy environment file:

```bash
copy .env.example .env
```

3. Start local Postgres:

```bash
docker compose up -d postgres
```

4. Run ingestion flow directly:

```bash
python -m ingestion.flows
```

5. (Equivalent Prefect deployment workflow)

```bash
prefect deployment build .\ingestion\flows.py:daily_ingestion -n daily
prefect deployment apply .\daily_ingestion-deployment.yaml
prefect deployment run "job-market-pulse-daily-ingestion/daily"
```

## Current normalized raw posting shape

```json
{
  "title": "string",
  "company": "string",
  "description": "string",
  "location": "string",
  "posted_date": "string",
  "source": "adzuna|remoteok",
  "raw_id": "string",
  "url": "string",
  "raw": {}
}
```

## Postgres tables written by ingestion flow

- `raw_postings`: deduped raw postings for downstream extraction/analytics.
- `ingestion_runs`: one row per run with metrics and failures.

## Phase 2 extraction

- Schema: [extraction/schema.py](extraction/schema.py)
- LLM provider abstraction: [extraction/llm_client.py](extraction/llm_client.py)
- Extraction flow: [extraction/extractor.py](extraction/extractor.py)
- Golden set + evaluation: [extraction/eval/golden_set.jsonl](extraction/eval/golden_set.jsonl), [extraction/eval/evaluate.py](extraction/eval/evaluate.py)

### Run structured extraction pipeline

```bash
python -m extraction.extractor
```

This reads rows from `raw_postings`, calls Groq, validates strict schema output, rejects untraceable contact fields, and writes results into `postings_structured`.

### Run extraction evaluation

```bash
python -m extraction.eval.evaluate
```

This computes field-level precision/recall/F1 and contact-field false-positive rate, then logs metrics to MLflow.

## Phase 3 warehouse and trend features

- dbt project: [warehouse/dbt_project](warehouse/dbt_project) (copy `profiles.yml.example` to your dbt profiles dir).
  - `stg_job_postings`: raw postings joined to their latest successful extraction.
  - `fct_skill_demand`: distinct postings per skill per day.
- Trend features: [analytics/trend_features.py](analytics/trend_features.py) compares 7-day skill demand with the prior 7 days and writes `analytics.skill_trend_features`.

```bash
cd warehouse/dbt_project && dbt run && dbt test
python -m analytics.trend_features
```

## Phase 4 forecasting

[analytics/forecast.py](analytics/forecast.py) builds a daily demand series per skill from `fct_skill_demand`, backtests a moving average and a linear trend on a 7-day holdout, and uses the lower-MAE model to forecast the next 7 days. Skills with under 14 days of history are skipped. Results go to `analytics.skill_forecasts` and summary metrics are logged to MLflow.

```bash
python -m analytics.forecast
```

## Phase 5 RAG

- [rag/embedder.py](rag/embedder.py): default `hashing` backend (384-dim signed feature hashing; offline, deterministic, lexical). Set `EMBEDDING_BACKEND=sentence-transformers` (and `pip install sentence-transformers`) for `all-MiniLM-L6-v2`, also 384-dim.
- [rag/embed.py](rag/embed.py) writes `posting_embeddings` (pgvector); [rag/retrieve.py](rag/retrieve.py) does cosine top-k; [rag/chat.py](rag/chat.py) answers via Groq using only retrieved postings, with citations.
- [rag/eval/evaluate_rag.py](rag/eval/evaluate_rag.py): topic hit rate over `eval_questions.jsonl`, logged to MLflow.

```bash
python -m rag.embed
python -m rag.chat
python -m rag.eval.evaluate_rag
```

## Phase 6 monitoring

- [monitoring/drift_check.py](monitoring/drift_check.py) flags two kinds of drift: the skill mix of the last 7 days vs the prior 28 (Jensen-Shannon divergence, threshold `DRIFT_JS_THRESHOLD`), and realized forecast error vs the recorded backtest error (ratio threshold `DRIFT_ERROR_RATIO`). Results go to `analytics.drift_runs` and MLflow.
- [monitoring/retrain_trigger.py](monitoring/retrain_trigger.py) re-runs forecasting when drift is detected, at most once per `RETRAIN_COOLDOWN_DAYS`.

```bash
python -m monitoring.drift_check
python -m monitoring.retrain_trigger
```

## Phase 7 dashboard and deployment

- Dashboard: [dashboard/app.py](dashboard/app.py) with tabs for skill trends, forecasts, pipeline (drift) health, and a RAG "Ask" box. Queries live in [dashboard/data.py](dashboard/data.py). Missing tables show a warning instead of an error.
- Run locally: `streamlit run dashboard/app.py`, or `docker compose --profile dashboard up --build`.
- Deploy: [infra/](infra) provisions an ECR repository and an AWS App Runner service (`terraform apply`; supply `database_url` and `groq_api_key`). Push the image to ECR first: apply the repository alone with `-target=aws_ecr_repository.dashboard`, build and push, then apply the rest. The database is expected to be an external pgvector-enabled Postgres. The Terraform has not been validated in CI.

## More job sources and profile matching

**Sources** (all free, no key): Adzuna and RemoteOK as before, plus [Remotive](https://remotive.com) and [Arbeitnow](https://www.arbeitnow.com). Remotive asks for at most about 4 fetches a day and credit/links back to its postings, so run ingestion once a day and keep the posting links (the dashboard shows them). Arbeitnow has no search, so its results are filtered by your query words.

**LinkedIn:** there is no public API for LinkedIn job search, and scraping it breaks LinkedIn's terms, so this project does not scrape it. Instead, open the dashboard's **My job matches** tab, expand **Add a job you found**, and paste any job (LinkedIn or otherwise); it is stored and matched like the rest.

**Profile matching** (`matching/`): enter your skills, optionally paste your resume text, target roles, location and remote preference. Each posting is scored 0-100 from skill overlap (60%), text similarity (25%) and a title match (15%), and you see which skills you have and which you are missing, plus the skills missing most often across your top matches. Skills are detected with a built-in vocabulary (`matching/skills.py`), so this works without Groq. Your profile lives only in the browser session and is not stored.
