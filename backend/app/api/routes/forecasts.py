import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import models as m, schemas as s
from app.db.database import get_db
from app.forecasting import predict

router = APIRouter()


@router.post("/forecasts/generate", response_model=s.ForecastOut)
def generate(req: s.ForecastRequest, db: Session = Depends(get_db)):
    try:
        return predict.forecast_product(db, req.product_id, req.horizon)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.get("/forecasts")
def list_forecasts(db: Session = Depends(get_db), horizon: int | None = None):
    q = db.query(m.Forecast, m.Product.sku).join(m.Product)
    if horizon:
        q = q.filter(m.Forecast.horizon == horizon)
    return [{"product_id": f.product_id, "sku": sku, "forecast_date": f.forecast_date, "horizon": f.horizon, "predicted_units": f.predicted_units,
             "model_name": f.model_name, "model_version": f.model_version, "generated_at": f.generated_at}
            for f, sku in q.order_by(m.Forecast.product_id, m.Forecast.horizon, m.Forecast.forecast_date).limit(5000)]


@router.get("/forecasts/model-runs")
def model_runs(db: Session = Depends(get_db)):
    runs = db.query(m.ModelRun).order_by(m.ModelRun.trained_at.desc(), m.ModelRun.id).limit(50).all()
    return [{"id": r.id, "model_name": r.model_name, "model_version": r.model_version, "trained_at": r.trained_at,
             "training_data_end_date": r.training_data_end_date, "is_selected": r.is_selected, "status": r.status,
             "overall_metrics": json.loads(r.validation_metrics_json)["overall"], "features": json.loads(r.feature_list_json)} for r in runs]


@router.get("/forecasts/{product_id}", response_model=s.ForecastOut)
def get_forecast(product_id: int, db: Session = Depends(get_db), horizon: int = Query(7)):
    if horizon not in (7, 15, 30):
        raise HTTPException(422, "horizon must be 7, 15 or 30")
    try:
        return predict.forecast_product(db, product_id, horizon)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.get("/forecasts/{product_id}/metrics")
def product_metrics(product_id: int, db: Session = Depends(get_db)):
    out = []
    for r in db.query(m.ModelRun).order_by(m.ModelRun.trained_at.desc()).limit(10):
        allm = json.loads(r.validation_metrics_json)
        out.append({"model_name": r.model_name, "model_version": r.model_version, "is_selected": r.is_selected,
                    "overall": allm["overall"], "product": allm["per_product"].get(str(product_id))})
    return out
