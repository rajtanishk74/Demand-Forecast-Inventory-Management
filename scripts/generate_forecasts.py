"""Generate and store 7/15/30-day forecasts for every active product (used by the recommendations page)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import models as m  # noqa: E402
from app.db.database import SessionLocal  # noqa: E402
from app.forecasting.predict import forecast_product  # noqa: E402

if __name__ == "__main__":
    db = SessionLocal()
    for p in db.query(m.Product).filter(m.Product.is_active.is_(True)):
        for h in (7, 15, 30):
            r = forecast_product(db, p.id, h)
        print(f"{p.sku:10s} {p.name:32s} 30-day total {r['total_predicted_units']:8.1f}  model={r['model_name']}")
