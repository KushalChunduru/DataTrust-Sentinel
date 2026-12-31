"""Isolation Forest anomaly detection wrapper."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import IsolationForest

from .statistical import AnomalyResult, Severity


@dataclass
class FeatureSet:
    """Engineered features from profiling results for a single run."""

    null_pct: float
    unique_pct: float
    mean: float
    stddev: float
    row_count: int
    schema_changed: int


def engineer_features(profiling_runs: list[dict]) -> NDArray[np.float64]:
    """Convert raw profiling results into feature matrix.

    Each dict should have keys: null_count, total_rows, distinct_count,
    mean, stddev, row_count, schema_changed.
    """
    rows = []
    for run in profiling_runs:
        total = run.get("total_rows", 1) or 1
        rows.append(
            [
                run.get("null_count", 0) / total,
                run.get("distinct_count", 0) / total,
                run.get("mean", 0.0) or 0.0,
                run.get("stddev", 0.0) or 0.0,
                run.get("row_count", 0),
                int(run.get("schema_changed", False)),
            ]
        )
    return np.array(rows, dtype=np.float64)


class IsolationForestDetector:
    """Wrapper around scikit-learn's Isolation Forest for profiling anomalies."""

    def __init__(
        self,
        contamination: float = 0.1,
        n_estimators: int = 100,
        random_state: int = 42,
        warning_percentile: float = 10.0,
        critical_percentile: float = 5.0,
    ) -> None:
        self.contamination = contamination
        self.warning_percentile = warning_percentile
        self.critical_percentile = critical_percentile
        self._model = IsolationForest(
            contamination=contamination,
            n_estimators=n_estimators,
            random_state=random_state,
        )
        self._fitted = False
        self._warning_threshold: float = 0.0
        self._critical_threshold: float = 0.0

    def fit(self, features: NDArray[np.float64]) -> IsolationForestDetector:
        if features.shape[0] < 2:
            raise ValueError("Need at least 2 samples to fit Isolation Forest")
        self._model.fit(features)
        scores = -self._model.score_samples(features)
        self._warning_threshold = float(np.percentile(scores, 100 - self.warning_percentile))
        self._critical_threshold = float(np.percentile(scores, 100 - self.critical_percentile))
        self._fitted = True
        return self

    def detect(self, features: NDArray[np.float64]) -> AnomalyResult:
        if not self._fitted:
            raise RuntimeError("Call fit() before detect()")
        scores = -self._model.score_samples(features)
        labels = []
        for s in scores:
            if s >= self._critical_threshold:
                labels.append(Severity.CRITICAL)
            elif s >= self._warning_threshold:
                labels.append(Severity.WARNING)
            else:
                labels.append(Severity.NORMAL)
        return AnomalyResult(
            scores=scores,
            labels=labels,
            threshold_warning=self._warning_threshold,
            threshold_critical=self._critical_threshold,
            method="isolation_forest",
        )

    def get_params(self) -> dict:
        return {
            "contamination": self.contamination,
            "n_estimators": self._model.n_estimators,
            "warning_percentile": self.warning_percentile,
            "critical_percentile": self.critical_percentile,
        }
