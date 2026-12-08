"""Train, compare and persist forecasting models with chronological validation.

Split: the last HOLDOUT_DAYS of every product's series form the test window; everything before it is training.
Each model forecasts the holdout window from the training end (true multi-step evaluation, no peeking).
Metrics are computed overall (all products pooled) and per product; the model with the lowest overall WAPE
(MAE if WAPE is unavailable) is marked as selected and saved with joblib.
"""
from __future__ import annotations

import json
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app import models as m
from app.core import config
from app.forecasting import evaluate
from app.forecasting.features import build_training_frame
from app.forecasting.models import make_models
from app.services.inventory import daily_demand_frame


def chronological_split(series: pd.DataFrame, holdout_days: int):
    end = series.day.max()
    cut = end - pd.Timedelta(days=holdout_days)
    return series[series.day <= cut], series[series.day > cut]


def evaluate_models(series: pd.DataFrame, holdout_days: int = config.HOLDOUT_DAYS, seed: int = 42):
    train, test = chronological_split(series, holdout_days)
    frame = build_training_frame(train)
    models = make_models(seed)
    results, fitted = {}, {}
    for mdl in models:
        mdl.fit(frame)
        ys, yh, per_product = [], [], {}
        for pid, g in train.groupby("product_id"):
            hist = g.set_index("day").units.astype(float)
            actual = test[test.product_id == pid].set_index("day").units.astype(float)
            if len(hist) < 35 or actual.empty:
                continue
            pred = mdl.predict_series(hist, len(actual), pid=pid, day0=series.day.min())
            per_product[int(pid)] = evaluate.all_metrics(actual.values, pred)
            ys.extend(actual.values); yh.extend(pred)
        results[mdl.name] = {"overall": evaluate.all_metrics(ys, yh), "per_product": per_product}
        fitted[mdl.name] = mdl
    return results, fitted, train.day.max().date()


def select_best(results: dict) -> str:
    def key(name):
        o = results[name]["overall"]
        return (o["wape"] if o["wape"] is not None else float("inf"), o["mae"])
    return min(results, key=key)


def train_and_store(db: Session, holdout_days: int = config.HOLDOUT_DAYS, seed: int = 42) -> dict:
    series = daily_demand_frame(db)
    if series.empty:
        raise ValueError("no sales history to train on")
    results, fitted, train_end = evaluate_models(series, holdout_days, seed)
    best = select_best(results)
    version = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    config.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    db.query(m.ModelRun).update({m.ModelRun.is_selected: False})
    for name, mdl in fitted.items():
        path = None
        if name == best or name.startswith(("hist_", "random_")):
            path = config.ARTIFACTS_DIR / f"{name}_{version}.joblib"
            joblib.dump({"model": mdl, "version": version, "features": getattr(mdl, "features", []), "train_end": str(train_end)}, path)
        db.add(m.ModelRun(model_name=name, model_version=version, training_data_end_date=train_end,
                          validation_metrics_json=json.dumps(results[name]), feature_list_json=json.dumps(getattr(mdl, "features", [])),
                          artifact_path=str(path) if path else None, is_selected=(name == best), status="ready"))
    db.commit()
    return {"version": version, "selected": best, "training_data_end_date": str(train_end), "holdout_days": holdout_days,
            "products": int(series.product_id.nunique()), "rows": int(len(series)),
            "comparison": {k: v["overall"] for k, v in results.items()}}
