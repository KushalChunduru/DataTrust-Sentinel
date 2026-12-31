"""STL decomposition-based anomaly detection."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from statsmodels.tsa.seasonal import STL

from .statistical import AnomalyResult, Severity


@dataclass
class STLComponents:
    """Decomposed time-series components."""

    trend: NDArray[np.float64]
    seasonal: NDArray[np.float64]
    residual: NDArray[np.float64]


class STLDetector:
    """Detect anomalies via STL decomposition of time-series metrics."""

    def __init__(
        self,
        period: int = 7,
        warning_sigma: float = 2.0,
        critical_sigma: float = 3.0,
        robust: bool = True,
    ) -> None:
        self.period = period
        self.warning_sigma = warning_sigma
        self.critical_sigma = critical_sigma
        self.robust = robust
        self._residual_std: float | None = None
        self._residual_mean: float | None = None

    def fit(self, values: NDArray[np.float64]) -> STLDetector:
        if len(values) < 2 * self.period:
            raise ValueError(
                f"STL needs at least {2 * self.period} points (2 * period={self.period})"
            )
        stl = STL(values, period=self.period, robust=self.robust)
        result = stl.fit()
        residual = result.resid
        self._residual_mean = float(np.nanmean(residual))
        self._residual_std = float(np.nanstd(residual, ddof=1))
        if self._residual_std == 0:
            self._residual_std = 1.0
        return self

    def detect(self, values: NDArray[np.float64]) -> AnomalyResult:
        if self._residual_std is None or self._residual_mean is None:
            raise RuntimeError("Call fit() before detect()")
        stl = STL(values, period=self.period, robust=self.robust)
        result = stl.fit()
        residual = result.resid

        scores = np.abs((residual - self._residual_mean) / self._residual_std)
        scores = np.nan_to_num(scores, nan=0.0)

        labels = []
        for s in scores:
            if s >= self.critical_sigma:
                labels.append(Severity.CRITICAL)
            elif s >= self.warning_sigma:
                labels.append(Severity.WARNING)
            else:
                labels.append(Severity.NORMAL)

        return AnomalyResult(
            scores=scores,
            labels=labels,
            threshold_warning=self.warning_sigma,
            threshold_critical=self.critical_sigma,
            method="stl",
        )

    def decompose(self, values: NDArray[np.float64]) -> STLComponents:
        stl = STL(values, period=self.period, robust=self.robust)
        result = stl.fit()
        return STLComponents(
            trend=np.array(result.trend),
            seasonal=np.array(result.seasonal),
            residual=np.array(result.resid),
        )

    def get_params(self) -> dict:
        return {
            "period": self.period,
            "warning_sigma": self.warning_sigma,
            "critical_sigma": self.critical_sigma,
            "robust": self.robust,
        }
