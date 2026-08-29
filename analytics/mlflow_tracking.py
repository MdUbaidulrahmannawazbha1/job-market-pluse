from __future__ import annotations

import os
from typing import Any

import mlflow


def configure_mlflow() -> None:
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "file:./mlruns")
    experiment_name = os.getenv("MLFLOW_EXPERIMENT_NAME", "job-market-pulse")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)


def log_metrics(run_name: str, metrics: dict[str, float], params: dict[str, Any] | None = None) -> None:
    configure_mlflow()
    with mlflow.start_run(run_name=run_name):
        if params:
            mlflow.log_params(params)
        mlflow.log_metrics(metrics)

