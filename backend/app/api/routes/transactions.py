from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import models as m, schemas as s
from app.db.database import get_db
from app.services import inventory as inv

router = APIRouter()


def sale_out(sale: m.Sale) -> s.SaleOut:
    o = s.SaleOut.model_validate(sale)
    for it, src in zip(o.items, sale.items):
        it.product_name, it.sku = src.product.name, src.product.sku
    return o


def po_out(po: m.PurchaseOrder) -> s.POOut:
    o = s.POOut.model_validate(po)
    o.supplier_name = po.supplier.name
    for it, src in zip(o.items, po.items):
        it.product_name, it.sku = src.product.name, src.product.sku
    return o


# ---------------------------------------------------------------- sales
@router.get("/sales")
def list_sales(db: Session = Depends(get_db), date_from: datetime | None = None, date_to: datetime | None = None,
               product_id: int | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)):
    q = db.query(m.Sale)
    if date_from:
        q = q.filter(m.Sale.sold_at >= date_from)
    if date_to:
        q = q.filter(m.Sale.sold_at <= date_to)
    if product_id:
        q = q.filter(m.Sale.items.any(m.SaleItem.product_id == product_id))
    total = q.count()
    rows = q.order_by(m.Sale.sold_at.desc(), m.Sale.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [sale_out(x) for x in rows]}


@router.post("/sales", response_model=s.SaleOut, status_code=201)
def create_sale(data: s.SaleIn, db: Session = Depends(get_db)):
    return sale_out(inv.create_sale(db, data))


@router.get("/sales/{sale_id}", response_model=s.SaleOut)
def get_sale(sale_id: int, db: Session = Depends(get_db)):
    sale = db.get(m.Sale, sale_id)
    if not sale:
        raise HTTPException(404, "sale not found")
    return sale_out(sale)


# ---------------------------------------------------------------- purchase orders
@router.get("/purchase-orders", response_model=list[s.POOut])
def list_pos(db: Session = Depends(get_db), status: str | None = None):
    q = db.query(m.PurchaseOrder)
    if status:
        q = q.filter(m.PurchaseOrder.status == status)
    return [po_out(x) for x in q.order_by(m.PurchaseOrder.ordered_at.desc(), m.PurchaseOrder.id.desc()).limit(200)]


@router.post("/purchase-orders", response_model=s.POOut, status_code=201)
def create_po(data: s.POIn, db: Session = Depends(get_db)):
    return po_out(inv.create_purchase_order(db, data))


@router.post("/purchase-orders/{order_id}/receive", response_model=s.POOut)
def receive_po(order_id: int, data: s.POReceiveIn, db: Session = Depends(get_db)):
    return po_out(inv.receive_purchase_order(db, order_id, data))


@router.post("/purchase-orders/{order_id}/cancel", response_model=s.POOut)
def cancel_po(order_id: int, db: Session = Depends(get_db)):
    po = db.get(m.PurchaseOrder, order_id)
    if not po:
        raise HTTPException(404, "purchase order not found")
    if po.status not in ("draft", "ordered"):
        raise HTTPException(409, f"cannot cancel an order in status {po.status}")
    po.status = "cancelled"; db.commit(); db.refresh(po)
    return po_out(po)
