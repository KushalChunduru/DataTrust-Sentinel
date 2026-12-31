"""Z-score and IQR anomaly detection methods."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray


class Severity(StrEnum):
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class AnomalyResult:
    scores: NDArray[np.float64]
    labels: list[Severity]
    threshold_warning: float
    threshold_critical: float
    method: str


class ZScoreDetector:
    """Detect anomalies using Z-score (standard deviations from the mean)."""

    def __init__(
        self,
        warning_threshold: float = 2.0,
        critical_threshold: float = 3.0,
    ) -> None:
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self._mean: float | None = None
        self._std: float | None = None

    def fit(self, data: NDArray[np.float64]) -> ZScoreDetector:
        clean = data[~np.isnan(data)]
        if len(clean) == 0:
            raise ValueError("Cannot fit on empty data")
        self._mean = float(np.mean(clean))
        self._std = float(np.std(clean, ddof=1)) if len(clean) > 1 else 1.0
        if self._std == 0:
            self._std = 1.0
        return self

    def detect(self, data: NDArray[np.float64]) -> AnomalyResult:
        if self._mean is None or self._std is None:
            raise RuntimeError("Call fit() before detect()")
        scores = np.abs((data - self._mean) / self._std)
        scores = np.nan_to_num(scores, nan=0.0)
        labels = []
        for s in scores:
            if s >= self.critical_threshold:
                labels.append(Severity.CRITICAL)
            elif s >= self.warning_threshold:
                labels.append(Severity.WARNING)
            else:
                labels.append(Severity.NORMAL)
        return AnomalyResult(
            scores=scores,
            labels=labels,
            threshold_warning=self.warning_threshold,
            threshold_critical=self.critical_threshold,
            method="zscore",
        )


class IQRDetector:
    """Detect anomalies using the Interquartile Range method."""

    def __init__(
        self,
        warning_factor: float = 1.5,
        critical_factor: float = 3.0,
    ) -> None:
        self.warning_factor = warning_factor
        self.critical_factor = critical_factor
        self._q1: float | None = None
        self._q3: float | None = None
        self._iqr: float | None = None

    def fit(self, data: NDArray[np.float64]) -> IQRDetector:
        clean = data[~np.isnan(data)]
        if len(clean) == 0:
            raise ValueError("Cannot fit on empty data")
        self._q1 = float(np.percentile(clean, 25))
        self._q3 = float(np.percentile(clean, 75))
        self._iqr = self._q3 - self._q1
        if self._iqr == 0:
            self._iqr = 1.0
        return self

    def detect(self, data: NDArray[np.float64]) -> AnomalyResult:
        if self._q1 is None or self._q3 is None or self._iqr is None:
            raise RuntimeError("Call fit() before detect()")
        lower_w = self._q1 - self.warning_factor * self._iqr
        upper_w = self._q3 + self.warning_factor * self._iqr
        lower_c = self._q1 - self.critical_factor * self._iqr
        upper_c = self._q3 + self.critical_factor * self._iqr

        scores = np.maximum(
            (data - self._q3) / self._iqr,
            (self._q1 - data) / self._iqr,
        )
        scores = np.clip(scores, 0, None)
        scores = np.nan_to_num(scores, nan=0.0)

        labels = []
        for v in data:
            if np.isnan(v):
                labels.append(Severity.NORMAL)
            elif v < lower_c or v > upper_c:
                labels.append(Severity.CRITICAL)
            elif v < lower_w or v > upper_w:
                labels.append(Severity.WARNING)
            else:
                labels.append(Severity.NORMAL)
        return AnomalyResult(
            scores=scores,
            labels=labels,
            threshold_warning=self.warning_factor,
            threshold_critical=self.critical_factor,
            method="iqr",
        )
