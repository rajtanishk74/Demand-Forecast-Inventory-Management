"""Builds explainable replenishment recommendations for every active product."""
from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy.orm import Session

from app import models as m
from app.forecasting.inventory_math import recommend
from app.forecasting.predict import latest_forecast_daily
from app.services import inventory as inv


def build_recommendations(db: Session, settings: dict, persist: bool = True) -> list[dict]:
    products = db.query(m.Product).filter(m.Product.is_active.is_(True)).all()
    oh, inc = inv.on_hand_map(db), inv.incoming_map(db)
    stats = inv.demand_stats(db, settings["demand_window_days"])
    out = []
    now = datetime.utcnow().replace(microsecond=0)
    if persist:
        db.query(m.InventoryRecommendation).delete()
    for p in products:
        st = stats.get(p.id, {"avg": 0.0, "std": 0.0})
        fc = latest_forecast_daily(db, p.id, p.lead_time_days + settings["review_period_days"])
        r = recommend(avg_daily_demand=st["avg"], demand_std=st["std"], lead_time_days=p.lead_time_days, service_level=settings["service_level"],
                      on_hand=oh.get(p.id, 0.0), incoming=inc.get(p.id, 0.0), review_period_days=settings["review_period_days"],
                      forecast_daily=fc, pack_size=p.pack_size, purchase_cost=p.purchase_cost, ordering_cost=settings["ordering_cost"],
                      holding_cost_rate=settings["holding_cost_rate"], safety_stock_override=p.safety_stock_override,
                      reorder_point_override=p.reorder_point_override)
        row = {"product_id": p.id, "sku": p.sku, "name": p.name, "supplier": p.supplier.name if p.supplier else None,
               "status": r["status"], "priority": r["priority"], "on_hand": oh.get(p.id, 0.0), "incoming": inc.get(p.id, 0.0),
               "inventory_position": r["inventory_position"], "avg_daily_demand": round(st["avg"], 2), "demand_std": round(st["std"], 2),
               "lead_time_days": p.lead_time_days, "forecast_demand_lead_time": r["forecast_demand_lead_time"], "safety_stock": r["safety_stock"],
               "reorder_point": r["reorder_point"], "eoq": r["eoq"], "target_stock": r["target_stock"],
               "suggested_order_quantity": r["suggested_order_quantity"], "order_value": round(r["suggested_order_quantity"] * p.purchase_cost, 2),
               "forecast_source": r["forecast_source"], "explanation": r["explanation"]}
        out.append(row)
        if persist:
            db.add(m.InventoryRecommendation(product_id=p.id, generated_at=now, on_hand=row["on_hand"], incoming_quantity=row["incoming"],
                                             inventory_position=row["inventory_position"], reorder_point=row["reorder_point"], safety_stock=row["safety_stock"],
                                             suggested_order_quantity=row["suggested_order_quantity"], status=row["status"], explanation_json=json.dumps(row["explanation"])))
    if persist:
        db.commit()
    out.sort(key=lambda r: (r["priority"], -r["order_value"]))
    return out
