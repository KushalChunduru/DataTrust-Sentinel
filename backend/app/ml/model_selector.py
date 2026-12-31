"""Auto model selection based on data characteristics."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum

import numpy as np
from numpy.typing import NDArray

logger = logging.getLogger(__name__)


class ModelChoice(str, Enum):
    ZSCORE = "zscore"
    IQR = "iqr"
    PROPHET = "prophet"
    STL = "stl"
    ISOLATION_FOREST = "isolation_forest"
    STL_IFOREST_ENSEMBLE = "stl_iforest_ensemble"


@dataclass
class SelectionResult:
    model: ModelChoice
    justification: str
    confidence: float
    data_characteristics: dict


def _has_seasonality(values: NDArray[np.float64], max_lag: int = 30) -> tuple[bool, int | None]:
    """Test for seasonality using autocorrelation peaks."""
    n = len(values)
    if n < max_lag * 2:
        return False, None
    clean = values[~np.isnan(values)]
    if len(clean) < max_lag * 2:
        return False, None
    centered = clean - np.mean(clean)
    var = np.var(centered)
    if var == 0:
        return False, None
    acf = np.correlate(centered, centered, mode="full")
    acf = acf[len(acf) // 2 :]
    acf = acf / (var * len(centered))
    # look for significant peaks in lag 2..max_lag
    threshold = 1.96 / np.sqrt(len(centered))
    best_lag = None
    best_acf = 0.0
    for lag in range(2, min(max_lag + 1, len(acf))):
        if acf[lag] > threshold and acf[lag] > best_acf:
            best_acf = acf[lag]
            best_lag = lag
    if best_lag is not None and best_acf > 0.3:
        return True, best_lag
    return False, None


def _is_stationary(values: NDArray[np.float64]) -> bool:
    """Quick stationarity check using Augmented Dickey-Fuller test."""
    try:
        from statsmodels.tsa.stattools import adfuller

        clean = values[~np.isnan(values)]
        if len(clean) < 20:
            return True
        result = adfuller(clean, autolag="AIC")
        return result[1] < 0.05  # p-value < 0.05 means stationary
    except Exception:
        return True


def select_model(
    values: NDArray[np.float64],
    n_features: int = 1,
    history_length: int | None = None,
) -> SelectionResult:
    """Select the best anomaly detection model based on data characteristics.

    Args:
        values: Time-series of a single metric (for univariate analysis)
            or the first column of multi-feature data.
        n_features: Number of features/columns in the dataset.
        history_length: Override for history length (defaults to len(values)).
    """
    values = np.asarray(values, dtype=np.float64)
    n = history_length or len(values)
    is_multivariate = n_features > 1
    has_season, detected_period = _has_seasonality(values)
    stationary = _is_stationary(values)

    chars = {
        "history_length": n,
        "n_features": n_features,
        "is_multivariate": is_multivariate,
        "has_seasonality": has_season,
        "detected_period": detected_period,
        "is_stationary": stationary,
    }

    if n < 30:
        reason = (
            f"Selected Z-score/IQR: insufficient history ({n} points < 30 minimum), "
            "using simple statistical methods"
        )
        return SelectionResult(
            model=ModelChoice.ZSCORE,
            justification=reason,
            confidence=0.6,
            data_characteristics=chars,
        )

    if has_season and not is_multivariate:
        reason = (
            f"Selected Prophet: univariate time-series with detected seasonality "
            f"(period={detected_period}), {n} data points"
        )
        return SelectionResult(
            model=ModelChoice.PROPHET,
            justification=reason,
            confidence=0.85,
            data_characteristics=chars,
        )

    if has_season and is_multivariate:
        reason = (
            f"Selected STL + Isolation Forest ensemble: multivariate dataset "
            f"({n_features} features) with seasonality (period={detected_period}), "
            f"{n} data points"
        )
        return SelectionResult(
            model=ModelChoice.STL_IFOREST_ENSEMBLE,
            justification=reason,
            confidence=0.80,
            data_characteristics=chars,
        )

    if not has_season and is_multivariate:
        reason = (
            f"Selected Isolation Forest: multivariate dataset ({n_features} features), "
            f"no clear seasonal pattern detected, {n} data points"
        )
        return SelectionResult(
            model=ModelChoice.ISOLATION_FOREST,
            justification=reason,
            confidence=0.85 if n >= 100 else 0.70,
            data_characteristics=chars,
        )

    # no seasonality, univariate
    reason = (
        f"Selected Z-score: univariate metric with no seasonality, "
        f"{n} data points, {'stationary' if stationary else 'non-stationary'}"
    )
    return SelectionResult(
        model=ModelChoice.ZSCORE,
        justification=reason,
        confidence=0.75 if stationary else 0.60,
        data_characteristics=chars,
    )
