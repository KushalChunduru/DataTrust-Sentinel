import numpy as np

from app.ml.model_selector import ModelChoice, select_model

RNG = np.random.default_rng(1)
SEASONAL = 100 + 10 * np.sin(np.arange(120) * 2 * np.pi / 7) + RNG.normal(0, 0.5, 120)
NOISE = RNG.normal(0, 1, 120)


def test_short_history_uses_simple_statistics():
    assert select_model(NOISE[:10]).model == ModelChoice.ZSCORE


def test_seasonality_routes_to_seasonal_models():
    assert select_model(SEASONAL).model == ModelChoice.PROPHET
    assert select_model(SEASONAL, n_features=3).model == ModelChoice.STL_IFOREST_ENSEMBLE


def test_stationary_noise_and_multivariate():
    assert select_model(NOISE).model not in (ModelChoice.PROPHET, ModelChoice.STL_IFOREST_ENSEMBLE)
    assert select_model(NOISE, n_features=4).model == ModelChoice.ISOLATION_FOREST
