"""Forecast error metrics. WAPE is preferred over MAPE for intermittent demand (zero actuals)."""
from __future__ import annotations

import numpy as np


def mae(y, yhat) -> float:
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float(np.mean(np.abs(y - yhat))) if len(y) else float("nan")


def rmse(y, yhat) -> float:
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float(np.sqrt(np.mean((y - yhat) ** 2))) if len(y) else float("nan")


def wape(y, yhat) -> float | None:
    """sum|y - yhat| / sum|y| x 100; None (not available) when the denominator is zero."""
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    denom = float(np.sum(np.abs(y)))
    if denom == 0:
        return None
    return float(100 * np.sum(np.abs(y - yhat)) / denom)


def all_metrics(y, yhat) -> dict:
    return {"mae": round(mae(y, yhat), 3), "rmse": round(rmse(y, yhat), 3), "wape": (round(wape(y, yhat), 2) if wape(y, yhat) is not None else None), "n": int(len(y))}
