"""Dashboard, profit and reporting queries. Every number is computed from the database."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models as m
from app.services import inventory as inv


def sales_items_frame(db: Session, days: int | None = None) -> pd.DataFrame:
    q = (select(m.Sale.sold_at, m.SaleItem.product_id, m.Product.sku, m.Product.name, m.Category.name.label("category"),
                m.SaleItem.quantity, m.SaleItem.unit_price, m.SaleItem.discount, m.SaleItem.unit_cost, m.SaleItem.line_total)
         .join(m.Sale, m.Sale.id == m.SaleItem.sale_id).join(m.Product, m.Product.id == m.SaleItem.product_id)
         .join(m.Category, m.Category.id == m.Product.category_id))
    df = pd.DataFrame(db.execute(q).all(), columns=["sold_at", "product_id", "sku", "name", "category", "quantity", "unit_price", "discount", "unit_cost", "line_total"])
    if df.empty:
        return df
    df["sold_at"] = pd.to_datetime(df.sold_at)
    df["day"] = df.sold_at.dt.normalize()
    df["revenue"] = df.line_total
    df["cogs"] = df.quantity * df.unit_cost          # COGS = units x purchase cost recorded at sale time (documented approximation)
    df["gross_profit"] = df.revenue - df.cogs
    if days:
        df = df[df.day > df.day.max() - timedelta(days=days)]
    return df


def stock_table(db: Session, settings: dict) -> list[dict]:
    products = db.query(m.Product).join(m.Category).all()
    oh, inc = inv.on_hand_map(db), inv.incoming_map(db)
    stats = inv.demand_stats(db, settings["demand_window_days"])
    rows = []
    for p in products:
        if not p.is_active:
            continue
        h, i = oh.get(p.id, 0.0), inc.get(p.id, 0.0)
        avg = stats.get(p.id, {}).get("avg", 0.0)
        cover = (h / avg) if avg > 0 else None
        if h <= 0:
            status = "stockout"
        elif cover is not None and cover <= p.lead_time_days:
            status = "low"
        elif cover is not None and cover > settings["excess_cover_days"]:
            status = "excess"
        else:
            status = "healthy"
        rows.append({"product_id": p.id, "sku": p.sku, "name": p.name, "category": p.category.name, "unit": p.unit, "on_hand": h,
                     "incoming": i, "inventory_position": h + i, "purchase_cost": p.purchase_cost, "stock_value": round(h * p.purchase_cost, 2),
                     "avg_daily_demand": round(avg, 2), "days_of_cover": round(cover, 1) if cover is not None else None, "status": status})
    return rows


def dashboard_summary(db: Session, settings: dict) -> dict:
    df = sales_items_frame(db)
    stock = stock_table(db, settings)
    last_day = df.day.max() if not df.empty else None
    today = df[df.day == last_day] if last_day is not None else df
    last7 = df[df.day > last_day - timedelta(days=7)] if last_day is not None else df
    status_counts = {s: sum(1 for r in stock if r["status"] == s) for s in ("stockout", "low", "excess", "healthy")}
    return {
        "as_of": last_day.date().isoformat() if last_day is not None else None,
        "is_demo_data": True,
        "active_products": len(stock),
        "today_units": float(today.quantity.sum()) if not df.empty else 0,
        "today_revenue": round(float(today.revenue.sum()), 2) if not df.empty else 0,
        "last7_units": float(last7.quantity.sum()) if not df.empty else 0,
        "last7_revenue": round(float(last7.revenue.sum()), 2) if not df.empty else 0,
        "last7_gross_profit": round(float(last7.gross_profit.sum()), 2) if not df.empty else 0,
        "inventory_value": round(sum(r["stock_value"] for r in stock), 2),
        "stockout_count": status_counts["stockout"], "low_stock_count": status_counts["low"],
        "excess_count": status_counts["excess"], "healthy_count": status_counts["healthy"],
        "excess_stock_value": round(sum(r["stock_value"] for r in stock if r["status"] == "excess"), 2),
        "open_purchase_orders": db.query(m.PurchaseOrder).filter(m.PurchaseOrder.status.in_(["ordered", "partially_received"])).count(),
    }


def sales_trend(db: Session, granularity: str = "daily", days: int = 90) -> list[dict]:
    df = sales_items_frame(db, days if granularity == "daily" else None)
    if df.empty:
        return []
    key = {"daily": df.day, "weekly": df.day.dt.to_period("W").dt.start_time, "monthly": df.day.dt.to_period("M").dt.start_time}[granularity]
    g = df.groupby(key).agg(units=("quantity", "sum"), revenue=("revenue", "sum"), gross_profit=("gross_profit", "sum")).round(2)
    return [{"period": k.date().isoformat(), **v} for k, v in g.to_dict("index").items()]


def top_products(db: Session, days: int = 30, by: str = "units", limit: int = 10) -> list[dict]:
    df = sales_items_frame(db, days)
    if df.empty:
        return []
    g = df.groupby(["product_id", "sku", "name", "category"]).agg(units=("quantity", "sum"), revenue=("revenue", "sum"), gross_profit=("gross_profit", "sum")).round(2)
    g = g.sort_values("revenue" if by == "revenue" else "units", ascending=False).head(limit).reset_index()
    return g.to_dict("records")


def profit_by(db: Session, level: str = "product", days: int | None = None) -> list[dict]:
    df = sales_items_frame(db, days)
    if df.empty:
        return []
    keys = ["category"] if level == "category" else ["product_id", "sku", "name", "category"]
    g = df.groupby(keys).agg(units=("quantity", "sum"), revenue=("revenue", "sum"), cogs=("cogs", "sum"), gross_profit=("gross_profit", "sum")).round(2)
    g["gross_margin_pct"] = (100 * g.gross_profit / g.revenue.replace(0, float("nan"))).round(1)
    return g.sort_values("gross_profit", ascending=False).reset_index().fillna(0).to_dict("records")


def stock_by_category(db: Session, settings: dict) -> list[dict]:
    rows = stock_table(db, settings)
    df = pd.DataFrame(rows)
    if df.empty:
        return []
    g = df.groupby("category").agg(products=("product_id", "count"), on_hand=("on_hand", "sum"), stock_value=("stock_value", "sum")).round(2)
    return g.reset_index().to_dict("records")


def recent_activity(db: Session, limit: int = 12) -> list[dict]:
    q = (select(m.InventoryMovement, m.Product.sku).join(m.Product).order_by(m.InventoryMovement.created_at.desc(), m.InventoryMovement.id.desc()).limit(limit))
    return [{"id": mv.id, "sku": sku, "movement_type": mv.movement_type, "quantity_change": mv.quantity_change,
             "reference": f"{mv.reference_type or ''} {mv.reference_id or ''}".strip(), "reason": mv.reason, "created_at": mv.created_at.isoformat()}
            for mv, sku in db.execute(q)]
