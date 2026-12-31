"""MLflow integration for tracking anomaly detection runs."""

from __future__ import annotations

import logging
import os
import re
from typing import Any

logger = logging.getLogger(__name__)

MLFLOW_TRACKING_URI = os.environ.get("MLFLOW_TRACKING_URI", "http://localhost:5000")
EXPERIMENT_NAME = "datatrust-anomaly-detection"


def _get_mlflow():
    """Lazy import of mlflow to avoid hard dependency."""
    try:
        import mlflow

        mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
        return mlflow
    except ImportError:
        logger.warning("mlflow not installed — tracking disabled")
        return None


def start_detection_run(
    dataset_name: str,
    model_name: str,
    model_params: dict[str, Any],
    tags: dict[str, str] | None = None,
) -> str | None:
    """Start a new MLflow run for an anomaly detection execution.

    Returns the run_id if MLflow is available, None otherwise.
    """
    mlflow = _get_mlflow()
    if mlflow is None:
        return None

    mlflow.set_experiment(EXPERIMENT_NAME)
    run = mlflow.start_run(
        run_name=f"{dataset_name}_{model_name}",
        tags={
            "dataset": dataset_name,
            "model": model_name,
            **(tags or {}),
        },
    )
    mlflow.log_params(
        {
            "dataset_name": dataset_name,
            "model_name": model_name,
            **{f"model_{k}": str(v) for k, v in model_params.items()},
        }
    )
    return str(run.info.run_id)


def log_detection_metrics(
    run_id: str,
    metrics: dict[str, float],
    step: int | None = None,
) -> None:
    """Log metrics for a detection run."""
    mlflow = _get_mlflow()
    if mlflow is None:
        return
    with mlflow.start_run(run_id=run_id):
        for name, value in metrics.items():
            mlflow.log_metric(name, value, step=step)


def log_model_artifact(
    run_id: str,
    artifact_path: str,
    local_path: str,
) -> None:
    """Log a model artifact (serialized model, plots, reports)."""
    mlflow = _get_mlflow()
    if mlflow is None:
        return
    with mlflow.start_run(run_id=run_id):
        mlflow.log_artifact(local_path, artifact_path)


def register_model(
    run_id: str,
    model_name: str,
    model_uri: str | None = None,
) -> str | None:
    """Register a model version in the MLflow model registry.

    Returns the model version string if successful.
    """
    mlflow = _get_mlflow()
    if mlflow is None:
        return None
    uri = model_uri or f"runs:/{run_id}/model"
    result = mlflow.register_model(uri, model_name)
    return str(result.version)


def end_detection_run(
    run_id: str,
    status: str = "FINISHED",
) -> None:
    """End an MLflow detection run."""
    mlflow = _get_mlflow()
    if mlflow is None:
        return
    with mlflow.start_run(run_id=run_id):
        mlflow.end_run(status=status)


def log_full_detection(
    dataset_name: str,
    model_name: str,
    model_params: dict[str, Any],
    detection_summary: dict[str, int],
    trust_score: float | None = None,
    justification: str = "",
    tags: dict[str, str] | None = None,
) -> str | None:
    """Convenience: log a complete detection run in one call."""
    run_id = start_detection_run(dataset_name, model_name, model_params, tags)
    if run_id is None:
        return None

    metrics: dict[str, float] = {
        "anomalies_total": float(detection_summary.get("total", 0)),
        "anomalies_normal": float(detection_summary.get("normal", 0)),
        "anomalies_warning": float(detection_summary.get("warning", 0)),
        "anomalies_critical": float(detection_summary.get("critical", 0)),
    }
    if trust_score is not None:
        metrics["trust_score"] = trust_score

    log_detection_metrics(run_id, metrics)

    mlflow = _get_mlflow()
    if mlflow and justification:
        with mlflow.start_run(run_id=run_id):
            mlflow.set_tag("model_selection_justification", justification[:250])

    end_detection_run(run_id)
    return run_id


def log_retune(asset_id: str, params: dict) -> None:
    """Record a retraining decision when MLflow is installed; do nothing otherwise."""
    mlflow = _get_mlflow()
    if mlflow is None:
        return
    try:
        with mlflow.start_run(run_name=f"retune-{asset_id}"):
            mlflow.log_params({"asset_id": asset_id, "contamination": params["new_contamination"]})
            mlflow.log_metrics(
                {
                    "precision": params["precision"],
                    "fpr": params["fpr"],
                    "previous_contamination": params["current_contamination"],
                }
            )
    except Exception:
        logger.warning("MLflow logging failed", exc_info=True)


def log_drift(asset_id: str, metrics: list[dict]) -> None:
    """Record drift statistics when MLflow is installed; do nothing otherwise."""
    mlflow = _get_mlflow()
    if mlflow is None or not metrics:
        return
    try:
        with mlflow.start_run(run_name=f"drift-{asset_id}"):
            mlflow.log_param("asset_id", asset_id)
            for metric in metrics:
                name = re.sub(r"[^\w./ -]", "_", f"{metric['metric_name']}.{metric['column_name']}")[:250]
                mlflow.log_metric(name, metric["value"])
    except Exception:
        logger.warning("MLflow logging failed", exc_info=True)
