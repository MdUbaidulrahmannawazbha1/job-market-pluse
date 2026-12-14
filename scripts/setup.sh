#!/usr/bin/env bash
# One-command local setup for macOS/Linux.
#   scripts/setup.sh          install deps, create .env, start Postgres
#   scripts/setup.sh --demo   also seed demo data and run the whole pipeline (no API keys needed)
# Set SKIP_DOCKER=1 to use a Postgres you already run (DATABASE_URL in .env).
set -euo pipefail
cd "$(dirname "$0")/.."

DEMO=0; [[ "${1:-}" == "--demo" ]] && DEMO=1

# The pinned dependencies (MLflow 2.16.2, pyarrow) only build on Python 3.11/3.12.
PYTHON=""
for candidate in python3.11 python3.12 python3; do
  if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 12) else 1)'; then
    PYTHON="$candidate"; break
  fi
done
[[ -n "$PYTHON" ]] || { echo "Python 3.11 or 3.12 is required (3.13+ cannot build the pinned dependencies)"; exit 1; }
if [[ "${SKIP_DOCKER:-0}" != "1" ]]; then
  command -v docker >/dev/null || { echo "Docker is required (or set SKIP_DOCKER=1 to use your own Postgres)"; exit 1; }
fi

echo "==> Python environment"
[[ -d .venv ]] || "$PYTHON" -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt dbt-postgres

echo "==> Config"
[[ -f .env ]] || cp .env.example .env
[[ -f warehouse/dbt_project/profiles.yml ]] || cp warehouse/dbt_project/profiles.yml.example warehouse/dbt_project/profiles.yml

if [[ "${SKIP_DOCKER:-0}" != "1" ]]; then
  echo "==> Postgres (Docker)"
  docker compose up -d --wait postgres
fi

if [[ $DEMO -eq 1 ]]; then
  echo "==> Demo pipeline"
  export PYTHONPATH="$PWD"
  python -m scripts.seed_demo_data
  (cd warehouse/dbt_project && dbt run && dbt test)
  python -m analytics.trend_features
  python -m analytics.forecast
  python -m monitoring.drift_check
  python -m rag.embed
  echo
  echo "Done. Start the dashboard with:  source .venv/bin/activate && streamlit run dashboard/app.py"
else
  echo
  echo "Done. Next: add your keys to .env, then 'source .venv/bin/activate' and 'python -m ingestion.flows'."
  echo "Or run 'scripts/setup.sh --demo' to try everything on demo data."
fi
