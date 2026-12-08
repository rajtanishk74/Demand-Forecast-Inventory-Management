from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import models as m, schemas as s
from app.db.database import get_db
from app.services import analytics, inventory as inv
from app.services.recommendations import build_recommendations
from app.services.settings import get_settings

router = APIRouter()


@router.get("/inventory", response_model=list[s.StockRow])
def stock(db: Session = Depends(get_db), status: str | None = None):
    rows = analytics.stock_table(db, get_settings(db))
    return [r for r in rows if not status or r["status"] == status]


@router.get("/inventory/recommendations", response_model=list[s.Recommendation])
def recommendations(db: Session = Depends(get_db), only_actionable: bool = False):
    rows = build_recommendations(db, get_settings(db))
    return [r for r in rows if not only_actionable or r["status"] != "ok"]


@router.get("/inventory/{product_id}/ledger", response_model=list[s.MovementOut])
def ledger(product_id: int, db: Session = Depends(get_db), limit: int = Query(100, le=1000)):
    if not db.get(m.Product, product_id):
        raise HTTPException(404, "product not found")
    return (db.query(m.InventoryMovement).filter(m.InventoryMovement.product_id == product_id)
            .order_by(m.InventoryMovement.created_at.desc(), m.InventoryMovement.id.desc()).limit(limit).all())


@router.post("/inventory/adjustments", response_model=s.MovementOut, status_code=201)
def adjustment(data: s.AdjustmentIn, db: Session = Depends(get_db)):
    return inv.adjust_stock(db, data)
