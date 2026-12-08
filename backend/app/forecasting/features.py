"""Leakage-safe feature engineering for daily product demand series.

Every lag / rolling feature for day t is computed from days <= t-1 (shift(1) before rolling), so the
target of day t never enters its own features. Rows are never shuffled; splits are chronological.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LAGS = (1, 7, 14, 28)
WINDOWS = (7, 14, 28)
FEATURES = (["dow", "weekofyear", "month", "is_weekend", "day_index"] + [f"lag_{l}" for l in LAGS]
            + [f"roll_mean_{w}" for w in WINDOWS] + [f"roll_std_{w}" for w in WINDOWS] + ["trend_7_28", "product_code", "product_mean_28"])


def add_calendar(df: pd.DataFrame) -> pd.DataFrame:
    d = df["day"]
    df["dow"] = d.dt.weekday
    df["weekofyear"] = d.dt.isocalendar().week.astype(int)
    df["month"] = d.dt.month
    df["is_weekend"] = (d.dt.weekday >= 5).astype(int)
    df["day_index"] = (d - d.min()).dt.days
    return df


def add_lags(df: pd.DataFrame) -> pd.DataFrame:
    """df must be a single product's series sorted by day with a contiguous daily index."""
    y = df["units"]
    for l in LAGS:
        df[f"lag_{l}"] = y.shift(l)
    shifted = y.shift(1)                                   # exclude the current day from every rolling window
    for w in WINDOWS:
        df[f"roll_mean_{w}"] = shifted.rolling(w, min_periods=1).mean()
        df[f"roll_std_{w}"] = shifted.rolling(w, min_periods=2).std().fillna(0.0)
    df["trend_7_28"] = df["roll_mean_7"] - df["roll_mean_28"]
    df["product_mean_28"] = df["roll_mean_28"]
    return df


def build_training_frame(series: pd.DataFrame) -> pd.DataFrame:
    """series: columns product_id, day, units (zero-filled daily). Returns rows with all features available."""
    parts = []
    for pid, g in series.sort_values(["product_id", "day"]).groupby("product_id"):
        g = g.copy().reset_index(drop=True)
        g = add_lags(add_calendar(g))
        g["product_code"] = pid
        parts.append(g)
    out = pd.concat(parts, ignore_index=True)
    return out.dropna(subset=[f"lag_{max(LAGS)}"]).reset_index(drop=True)


def features_for_next_day(history: pd.Series, next_day: pd.Timestamp, pid: int, day0: pd.Timestamp) -> dict:
    """Feature row for forecasting `next_day` given the series `history` (indexed by day, ending the day before)."""
    vals = history.values.astype(float)
    row = {"dow": next_day.weekday(), "weekofyear": int(next_day.isocalendar()[1]), "month": next_day.month,
           "is_weekend": int(next_day.weekday() >= 5), "day_index": (next_day - day0).days, "product_code": pid}
    for l in LAGS:
        row[f"lag_{l}"] = vals[-l] if len(vals) >= l else np.nan
    for w in WINDOWS:
        win = vals[-w:]
        row[f"roll_mean_{w}"] = float(np.mean(win)) if len(win) else np.nan
        row[f"roll_std_{w}"] = float(np.std(win, ddof=1)) if len(win) > 1 else 0.0
    row["trend_7_28"] = row["roll_mean_7"] - row["roll_mean_28"]
    row["product_mean_28"] = row["roll_mean_28"]
    return row
