"""Prophet-based time-series anomaly detection."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .statistical import AnomalyResult, Severity

logger = logging.getLogger(__name__)


@dataclass
class ProphetForecast:
    """Prophet forecast with anomaly bands."""

    timestamps: list[pd.Timestamp]
    actual: list[float]
    predicted: list[float]
    lower_band: list[float]
    upper_band: list[float]
    anomaly_scores: list[float]


class ProphetDetector:
    """Detect anomalies in time-series metrics using Meta's Prophet."""

    def __init__(
        self,
        interval_width: float = 0.95,
        changepoint_prior_scale: float = 0.05,
        seasonality_mode: str = "multiplicative",
    ) -> None:
        self.interval_width = interval_width
        self.changepoint_prior_scale = changepoint_prior_scale
        self.seasonality_mode = seasonality_mode
        self._model: Any = None
        self._fitted = False

    def fit(self, timestamps: list, values: list[float]) -> ProphetDetector:
        from prophet import Prophet

        df = pd.DataFrame({"ds": pd.to_datetime(timestamps), "y": values})
        df = df.dropna(subset=["y"])
        if len(df) < 10:
            raise ValueError("Prophet needs at least 10 data points")
        self._model = Prophet(
            interval_width=self.interval_width,
            changepoint_prior_scale=self.changepoint_prior_scale,
            seasonality_mode=self.seasonality_mode,
        )
        self._model.fit(df)
        self._fitted = True
        return self

    def detect(self, timestamps: list, values: list[float]) -> AnomalyResult:
        if not self._fitted or self._model is None:
            raise RuntimeError("Call fit() before detect()")
        df = pd.DataFrame({"ds": pd.to_datetime(timestamps), "y": values})
        forecast = self._model.predict(df[["ds"]])
        merged = df.merge(forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]], on="ds")

        band_width = merged["yhat_upper"] - merged["yhat_lower"]
        band_width = band_width.replace(0, 1.0)
        deviation = np.abs(merged["y"] - merged["yhat"])
        scores = (deviation / (band_width / 2)).values.astype(np.float64)
        scores = np.nan_to_num(scores, nan=0.0)

        labels = []
        for _i, row in merged.iterrows():
            y = row["y"]
            if np.isnan(y):
                labels.append(Severity.NORMAL)
                continue
            margin = (row["yhat_upper"] - row["yhat_lower"]) * 0.25
            if y < row["yhat_lower"] - margin or y > row["yhat_upper"] + margin:
                labels.append(Severity.CRITICAL)
            elif y < row["yhat_lower"] or y > row["yhat_upper"]:
                labels.append(Severity.WARNING)
            else:
                labels.append(Severity.NORMAL)

        return AnomalyResult(
            scores=scores,
            labels=labels,
            threshold_warning=1.0,
            threshold_critical=1.5,
            method="prophet",
        )

    def forecast(self, timestamps: list, values: list[float], periods: int = 7) -> ProphetForecast:
        if not self._fitted or self._model is None:
            raise RuntimeError("Call fit() before forecast()")
        future = self._model.make_future_dataframe(periods=periods)
        forecast_df = self._model.predict(future)

        df_actual = pd.DataFrame({"ds": pd.to_datetime(timestamps), "y": values})
        merged = forecast_df.merge(df_actual, on="ds", how="left")
        actual_vals = merged["y"].fillna(float("nan")).tolist()

        band_width = forecast_df["yhat_upper"] - forecast_df["yhat_lower"]
        band_width = band_width.replace(0, 1.0)
        deviation = np.abs(merged["y"].fillna(forecast_df["yhat"]) - forecast_df["yhat"])
        scores = (deviation / (band_width / 2)).values.astype(np.float64)
        scores = np.nan_to_num(scores, nan=0.0).tolist()

        return ProphetForecast(
            timestamps=forecast_df["ds"].tolist(),
            actual=actual_vals,
            predicted=forecast_df["yhat"].tolist(),
            lower_band=forecast_df["yhat_lower"].tolist(),
            upper_band=forecast_df["yhat_upper"].tolist(),
            anomaly_scores=scores,
        )

    def get_params(self) -> dict:
        return {
            "interval_width": self.interval_width,
            "changepoint_prior_scale": self.changepoint_prior_scale,
            "seasonality_mode": self.seasonality_mode,
        }
