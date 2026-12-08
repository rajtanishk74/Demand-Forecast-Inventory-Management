from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.services import analytics
from app.services.settings import get_settings

router = APIRouter()


@router.get("/dashboard/summary")
def summary(db: Session = Depends(get_db)):
    return analytics.dashboard_summary(db, get_settings(db))


@router.get("/dashboard/sales-trend")
def sales_trend(db: Session = Depends(get_db), granularity: str = Query("daily", pattern="^(daily|weekly|monthly)$"), days: int = Query(90, ge=7, le=730)):
    return analytics.sales_trend(db, granularity, days)


@router.get("/dashboard/top-products")
def top(db: Session = Depends(get_db), days: int = 30, by: str = Query("units", pattern="^(units|revenue)$"), limit: int = 10):
    return analytics.top_products(db, days, by, limit)


@router.get("/dashboard/stock-alerts")
def alerts(db: Session = Depends(get_db)):
    rows = analytics.stock_table(db, get_settings(db))
    return [r for r in rows if r["status"] != "healthy"]


@router.get("/dashboard/stock-by-category")
def stock_by_category(db: Session = Depends(get_db)):
    return analytics.stock_by_category(db, get_settings(db))


@router.get("/dashboard/recent-activity")
def recent(db: Session = Depends(get_db), limit: int = 12):
    return analytics.recent_activity(db, limit)


@router.get("/analytics/profit")
def profit(db: Session = Depends(get_db), level: str = Query("product", pattern="^(product|category)$"), days: int | None = None):
    return analytics.profit_by(db, level, days)
