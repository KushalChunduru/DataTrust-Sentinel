"""Main anomaly detection orchestrator."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from .model_selector import ModelChoice, SelectionResult, select_model
from .models.isolation_forest import IsolationForestDetector, engineer_features
from .models.prophet_model import ProphetDetector
from .models.statistical import AnomalyResult, IQRDetector, Severity, ZScoreDetector
from .models.stl_model import STLDetector

logger = logging.getLogger(__name__)


@dataclass
class DetectionRun:
    """Result of a full anomaly detection run."""

    model_selection: SelectionResult
    results: dict[str, AnomalyResult]
    summary: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        normal = warning = critical = 0
        for result in self.results.values():
            for label in result.labels:
                if label == Severity.NORMAL:
                    normal += 1
                elif label == Severity.WARNING:
                    warning += 1
                else:
                    critical += 1
        self.summary = {
            "normal": normal,
            "warning": warning,
            "critical": critical,
            "total": normal + warning + critical,
        }


class AnomalyDetector:
    """Orchestrates anomaly detection across profiling run results.

    Takes time-series of metrics per column from profiling runs and
    auto-selects the best model for detection.
    """

    def __init__(self, model_override: ModelChoice | None = None, contamination: float = 0.1) -> None:
        self._model_override = model_override
        self._contamination = contamination

    def detect(
        self,
        metrics: dict[str, NDArray[np.float64]],
        timestamps: list | None = None,
        profiling_runs: list[dict] | None = None,
    ) -> DetectionRun:
        """Run anomaly detection on profiling metrics.

        Args:
            metrics: Mapping of metric_name -> time-series values.
            timestamps: Timestamps for each data point (needed for Prophet).
            profiling_runs: Raw profiling run dicts (needed for Isolation Forest
                feature engineering).
        """
        if not metrics:
            raise ValueError("No metrics provided for detection")

        first_metric = next(iter(metrics.values()))
        n_features = len(metrics)

        if self._model_override:
            selection = SelectionResult(
                model=self._model_override,
                justification=f"Model override: {self._model_override.value}",
                confidence=1.0,
                data_characteristics={"override": True},
            )
        else:
            selection = select_model(
                values=first_metric,
                n_features=n_features,
            )

        logger.info("Model selection: %s", selection.justification)
        results = self._run_model(selection.model, metrics, timestamps, profiling_runs)
        return DetectionRun(model_selection=selection, results=results)

    def _run_model(
        self,
        model: ModelChoice,
        metrics: dict[str, NDArray[np.float64]],
        timestamps: list | None,
        profiling_runs: list[dict] | None,
    ) -> dict[str, AnomalyResult]:
        if model == ModelChoice.ZSCORE:
            return self._run_zscore(metrics)
        if model == ModelChoice.IQR:
            return self._run_iqr(metrics)
        if model == ModelChoice.PROPHET:
            return self._run_prophet(metrics, timestamps)
        if model == ModelChoice.STL:
            return self._run_stl(metrics)
        if model == ModelChoice.ISOLATION_FOREST:
            return self._run_isolation_forest(metrics, profiling_runs)
        if model == ModelChoice.STL_IFOREST_ENSEMBLE:
            return self._run_ensemble(metrics, timestamps, profiling_runs)
        raise ValueError(f"Unknown model: {model}")

    def _run_zscore(self, metrics: dict[str, NDArray[np.float64]]) -> dict[str, AnomalyResult]:
        results = {}
        for name, values in metrics.items():
            try:
                detector = ZScoreDetector()
                detector.fit(values)
                results[name] = detector.detect(values)
            except Exception as e:
                logger.warning("Z-score failed for %s: %s", name, e)
        return results

    def _run_iqr(self, metrics: dict[str, NDArray[np.float64]]) -> dict[str, AnomalyResult]:
        results = {}
        for name, values in metrics.items():
            try:
                detector = IQRDetector()
                detector.fit(values)
                results[name] = detector.detect(values)
            except Exception as e:
                logger.warning("IQR failed for %s: %s", name, e)
        return results

    def _run_prophet(
        self,
        metrics: dict[str, NDArray[np.float64]],
        timestamps: list | None,
    ) -> dict[str, AnomalyResult]:
        if timestamps is None:
            logger.warning("Prophet requires timestamps, falling back to Z-score")
            return self._run_zscore(metrics)
        results = {}
        for name, values in metrics.items():
            try:
                detector = ProphetDetector()
                detector.fit(timestamps, values.tolist())
                results[name] = detector.detect(timestamps, values.tolist())
            except Exception as e:
                logger.warning("Prophet failed for %s, falling back to Z-score: %s", name, e)
                try:
                    zd = ZScoreDetector()
                    zd.fit(values)
                    results[name] = zd.detect(values)
                except Exception:
                    pass
        return results

    def _run_stl(self, metrics: dict[str, NDArray[np.float64]]) -> dict[str, AnomalyResult]:
        results = {}
        for name, values in metrics.items():
            try:
                detector = STLDetector()
                detector.fit(values)
                results[name] = detector.detect(values)
            except Exception as e:
                logger.warning("STL failed for %s, falling back to Z-score: %s", name, e)
                try:
                    zd = ZScoreDetector()
                    zd.fit(values)
                    results[name] = zd.detect(values)
                except Exception:
                    pass
        return results

    def _run_isolation_forest(
        self,
        metrics: dict[str, NDArray[np.float64]],
        profiling_runs: list[dict] | None,
    ) -> dict[str, AnomalyResult]:
        if profiling_runs is not None and len(profiling_runs) >= 2:
            features = engineer_features(profiling_runs)
            detector = IsolationForestDetector(contamination=self._contamination)
            detector.fit(features)
            return {"multivariate": detector.detect(features)}
        # fall back to per-metric Z-score
        return self._run_zscore(metrics)

    def _run_ensemble(
        self,
        metrics: dict[str, NDArray[np.float64]],
        timestamps: list | None,
        profiling_runs: list[dict] | None,
    ) -> dict[str, AnomalyResult]:
        stl_results = self._run_stl(metrics)
        iforest_results = self._run_isolation_forest(metrics, profiling_runs)
        combined = {}
        combined.update({f"stl_{k}": v for k, v in stl_results.items()})
        combined.update({f"iforest_{k}": v for k, v in iforest_results.items()})
        return combined
