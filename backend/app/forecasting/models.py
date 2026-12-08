"""Baseline and ML forecasters sharing one interface: fit(frame) / predict_series(history, horizon)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor

from app.forecasting.features import FEATURES, features_for_next_day


class NaiveLast:
    name = "naive_last"
    def fit(self, frame): return self
    def predict_series(self, history: pd.Series, horizon: int, pid=None, day0=None):
        return np.full(horizon, float(history.iloc[-1]) if len(history) else 0.0)


class SeasonalNaive:
    """Same weekday last week."""
    name = "seasonal_naive_7"
    def fit(self, frame): return self
    def predict_series(self, history: pd.Series, horizon: int, pid=None, day0=None):
        vals = history.values.astype(float)
        if len(vals) < 7:
            return np.full(horizon, vals.mean() if len(vals) else 0.0)
        last_week = vals[-7:]
        return np.array([last_week[i % 7] for i in range(horizon)])


class MovingAverage:
    name = "moving_average_7"
    def __init__(self, window=7): self.window = window
    def fit(self, frame): return self
    def predict_series(self, history: pd.Series, horizon: int, pid=None, day0=None):
        vals = history.values.astype(float)
        return np.full(horizon, vals[-self.window:].mean() if len(vals) else 0.0)


class SklearnRecursive:
    """Global model (all products, product code as a feature) applied recursively one day at a time."""
    def __init__(self, name: str, estimator):
        self.name, self.est, self.features = name, estimator, list(FEATURES)

    def fit(self, frame: pd.DataFrame):
        self.est.fit(frame[self.features].values, frame["units"].values)
        return self

    def predict_series(self, history: pd.Series, horizon: int, pid=None, day0=None):
        hist = history.copy()
        day0 = day0 if day0 is not None else hist.index.min()
        out = []
        for h in range(1, horizon + 1):
            nxt = hist.index.max() + pd.Timedelta(days=1)
            row = features_for_next_day(hist, nxt, pid, day0)
            x = np.array([[row[f] for f in self.features]], dtype=float)
            x = np.nan_to_num(x, nan=0.0)
            yhat = max(0.0, float(self.est.predict(x)[0]))        # non-negative output constraint (clipping, documented)
            hist.loc[nxt] = yhat
            out.append(yhat)
        return np.array(out)


def make_models(seed: int = 42) -> list:
    return [
        NaiveLast(), SeasonalNaive(), MovingAverage(7),
        SklearnRecursive("hist_gradient_boosting", HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=6, min_samples_leaf=20, random_state=seed)),
        SklearnRecursive("random_forest", RandomForestRegressor(n_estimators=200, min_samples_leaf=5, n_jobs=-1, random_state=seed)),
    ]
