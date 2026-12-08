"""Generate and persist product forecasts using the selected model run (or a labelled baseline fallback)."""
from __future__ import annotations

import json
from datetime import datetime

import joblib
import pandas as pd
from sqlalchemy.orm import Session

from app import models as m
from app.core import config
from app.forecasting.models import SeasonalNaive
from app.services.inventory import daily_demand_frame

_cache: dict[str, object] = {}


def selected_run(db: Session) -> m.ModelRun | None:
    return db.query(m.ModelRun).filter(m.ModelRun.is_selected.is_(True), m.ModelRun.status == "ready").order_by(m.ModelRun.trained_at.desc()).first()


def load_model(run: m.ModelRun):
    if run.artifact_path:
        if run.artifact_path not in _cache:
            _cache[run.artifact_path] = joblib.load(run.artifact_path)["model"]
        return _cache[run.artifact_path]
    from app.forecasting.models import make_models
    return next(mm for mm in make_models() if mm.name == run.model_name)


def forecast_product(db: Session, product_id: int, horizon: int) -> dict:
    product = db.get(m.Product, product_id)
    if not product:
        raise LookupError("product not found")
    series = daily_demand_frame(db, product_id)
    history_days = int(len(series))
    run = selected_run(db)
    warning, fallback = None, False
    if series.empty:
        hist = pd.Series(dtype=float)
        model, model_name, version = SeasonalNaive(), "no_history", "n/a"
        warning, fallback = "No sales history for this product; forecast is zero. Import or record sales first.", True
    else:
        hist = series.set_index("day").units.astype(float)
        if run is None:
            model, model_name, version = SeasonalNaive(), "seasonal_naive_7 (no trained model)", "baseline"
            warning, fallback = "No trained model run found. Run `python scripts/train_models.py`; showing a seasonal-naive baseline.", True
        elif history_days < config.MIN_HISTORY_DAYS_FOR_ML:
            model, model_name, version = SeasonalNaive(), "seasonal_naive_7 (insufficient history)", "baseline"
            warning, fallback = f"Only {history_days} days of history (< {config.MIN_HISTORY_DAYS_FOR_ML}); showing a seasonal-naive baseline instead of the ML model.", True
        else:
            model, model_name, version = load_model(run), run.model_name, run.model_version
    if len(hist):
        preds = model.predict_series(hist, horizon, pid=product_id, day0=hist.index.min())
        start = hist.index.max() + pd.Timedelta(days=1)
    else:
        preds, start = [0.0] * horizon, pd.Timestamp.utcnow().normalize()
    dates = pd.date_range(start, periods=horizon, freq="D")
    now = datetime.utcnow().replace(microsecond=0)
    db.query(m.Forecast).filter(m.Forecast.product_id == product_id, m.Forecast.horizon == horizon).delete()
    for d, p in zip(dates, preds):
        db.add(m.Forecast(product_id=product_id, forecast_date=d.date(), horizon=horizon, predicted_units=round(float(p), 2),
                          model_name=model_name, model_version=version, generated_at=now))
    db.commit()
    metrics = None
    if run and not fallback:
        allm = json.loads(run.validation_metrics_json)
        metrics = {"overall": allm["overall"], "product": allm["per_product"].get(str(product_id)), "holdout_days": config.HOLDOUT_DAYS}
    tail = hist.tail(60)
    return {"product_id": product_id, "sku": product.sku, "name": product.name, "horizon": horizon, "model_name": model_name,
            "model_version": version, "generated_at": now, "training_data_end_date": run.training_data_end_date if run and not fallback else None,
            "history_days": history_days, "is_baseline_fallback": fallback, "warning": warning, "validation_metrics": metrics,
            "total_predicted_units": round(float(sum(preds)), 1),
            "points": [{"forecast_date": d.date(), "predicted_units": round(float(p), 2)} for d, p in zip(dates, preds)],
            "history": [{"day": d.date().isoformat(), "units": float(v)} for d, v in tail.items()]}


def latest_forecast_daily(db: Session, product_id: int, min_days: int) -> list[float] | None:
    """Stored forecast values for recommendations (longest horizon available covering min_days), else None."""
    for h in (30, 15, 7):
        rows = db.query(m.Forecast).filter(m.Forecast.product_id == product_id, m.Forecast.horizon == h).order_by(m.Forecast.forecast_date).all()
        if rows and len(rows) >= min(min_days, h):
            return [r.predicted_units for r in rows]
    return None
