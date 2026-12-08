"""Stock ledger, sales, purchasing and adjustments. All stock changes go through the ledger inside one transaction."""
from __future__ import annotations

from datetime import datetime, date, timedelta

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models as m


# ---------------------------------------------------------------- stock queries
def on_hand_map(db: Session, product_ids: list[int] | None = None) -> dict[int, float]:
    q = select(m.InventoryMovement.product_id, func.coalesce(func.sum(m.InventoryMovement.quantity_change), 0)).group_by(m.InventoryMovement.product_id)
    if product_ids:
        q = q.where(m.InventoryMovement.product_id.in_(product_ids))
    return {pid: float(v) for pid, v in db.execute(q)}


def incoming_map(db: Session) -> dict[int, float]:
    """Ordered-but-not-received quantity on open purchase orders."""
    q = (select(m.PurchaseOrderItem.product_id, func.sum(m.PurchaseOrderItem.ordered_quantity - m.PurchaseOrderItem.received_quantity))
         .join(m.PurchaseOrder).where(m.PurchaseOrder.status.in_(["ordered", "partially_received"]))
         .group_by(m.PurchaseOrderItem.product_id))
    return {pid: float(v or 0) for pid, v in db.execute(q)}


def on_hand(db: Session, product_id: int) -> float:
    return on_hand_map(db, [product_id]).get(product_id, 0.0)


def daily_demand_frame(db: Session, product_id: int | None = None) -> pd.DataFrame:
    """Daily units sold per product with zero-filled gaps (sales recorded, which may understate demand during stockouts)."""
    q = select(m.SaleItem.product_id, func.date(m.Sale.sold_at).label("day"), func.sum(m.SaleItem.quantity).label("units")) \
        .join(m.Sale).group_by(m.SaleItem.product_id, func.date(m.Sale.sold_at))
    if product_id:
        q = q.where(m.SaleItem.product_id == product_id)
    df = pd.DataFrame(db.execute(q).all(), columns=["product_id", "day", "units"])
    if df.empty:
        return df
    df["day"] = pd.to_datetime(df.day)
    frames = []
    for pid, g in df.groupby("product_id"):
        idx = pd.date_range(g.day.min(), df.day.max(), freq="D")
        s = g.set_index("day").units.reindex(idx, fill_value=0.0)
        frames.append(pd.DataFrame({"product_id": pid, "day": idx, "units": s.values}))
    return pd.concat(frames, ignore_index=True)


def demand_stats(db: Session, window_days: int) -> dict[int, dict]:
    """Average and standard deviation of daily demand over the trailing window, per product."""
    df = daily_demand_frame(db)
    if df.empty:
        return {}
    end = df.day.max()
    recent = df[df.day > end - timedelta(days=window_days)]
    out = {}
    for pid, g in recent.groupby("product_id"):
        full = g.set_index("day").units.reindex(pd.date_range(end - timedelta(days=window_days - 1), end), fill_value=0.0)
        out[pid] = {"avg": float(full.mean()), "std": float(full.std(ddof=0)), "history_days": int(df[df.product_id == pid].shape[0]), "last_day": end.date()}
    return out


# ---------------------------------------------------------------- numbering
def next_number(db: Session, model, column, prefix: str) -> str:
    last = db.execute(select(func.max(column))).scalar()
    n = int(last.split("-")[-1]) + 1 if last else 1
    return f"{prefix}-{n:06d}"


# ---------------------------------------------------------------- sales
def create_sale(db: Session, data, created_by="demo-user", source="pos", enforce_stock=True) -> m.Sale:
    products = {p.id: p for p in db.query(m.Product).filter(m.Product.id.in_([i.product_id for i in data.items])).all()}
    missing = [i.product_id for i in data.items if i.product_id not in products]
    if missing:
        raise HTTPException(404, f"unknown product id(s): {missing}")
    try:
        stock = on_hand_map(db, list(products))
        needed: dict[int, float] = {}
        for i in data.items:
            needed[i.product_id] = needed.get(i.product_id, 0) + i.quantity
        if enforce_stock:
            short = [(products[pid].sku, stock.get(pid, 0), q) for pid, q in needed.items() if stock.get(pid, 0) < q]
            if short:
                raise HTTPException(409, "insufficient stock: " + "; ".join(f"{sku} on hand {oh:g}, requested {q:g}" for sku, oh, q in short))
        sale = m.Sale(transaction_number=next_number(db, m.Sale, m.Sale.transaction_number, "SAL"),
                      sold_at=data.sold_at or datetime.utcnow().replace(microsecond=0),
                      customer_reference=data.customer_reference, created_by=created_by, source=source)
        db.add(sale); db.flush()
        total = 0.0
        for i in data.items:
            p = products[i.product_id]
            price = p.selling_price if i.unit_price is None else i.unit_price
            line_total = round(max(0.0, i.quantity * price - i.discount), 2)   # totals are always computed server-side
            db.add(m.SaleItem(sale_id=sale.id, product_id=p.id, quantity=i.quantity, unit_price=price, discount=i.discount,
                              unit_cost=p.purchase_cost, line_total=line_total))
            db.add(m.InventoryMovement(product_id=p.id, movement_type="sale", quantity_change=-i.quantity, reference_type="sale",
                                       reference_id=sale.id, created_by=created_by, created_at=sale.sold_at))
            total += line_total
        sale.total_amount = round(total, 2)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(sale)
    return sale


# ---------------------------------------------------------------- purchase orders
def create_purchase_order(db: Session, data, created_by="demo-user") -> m.PurchaseOrder:
    supplier = db.get(m.Supplier, data.supplier_id)
    if not supplier:
        raise HTTPException(404, "supplier not found")
    products = {p.id: p for p in db.query(m.Product).filter(m.Product.id.in_([i.product_id for i in data.items])).all()}
    missing = [i.product_id for i in data.items if i.product_id not in products]
    if missing:
        raise HTTPException(404, f"unknown product id(s): {missing}")
    po = m.PurchaseOrder(purchase_number=next_number(db, m.PurchaseOrder, m.PurchaseOrder.purchase_number, "PO"),
                         supplier_id=supplier.id, status="ordered", created_by=created_by,
                         expected_delivery_at=data.expected_delivery_at or (date.today() + timedelta(days=supplier.lead_time_days)))
    db.add(po); db.flush()
    for i in data.items:
        p = products[i.product_id]
        db.add(m.PurchaseOrderItem(purchase_order_id=po.id, product_id=p.id, ordered_quantity=i.ordered_quantity,
                                   unit_cost=p.purchase_cost if i.unit_cost is None else i.unit_cost))
    db.commit(); db.refresh(po)
    return po


def receive_purchase_order(db: Session, po_id: int, data, created_by="demo-user") -> m.PurchaseOrder:
    po = db.get(m.PurchaseOrder, po_id)
    if not po:
        raise HTTPException(404, "purchase order not found")
    if po.status in ("received", "cancelled"):
        raise HTTPException(409, f"purchase order is {po.status}")
    items = {i.product_id: i for i in po.items}
    try:
        for r in data.items:
            it = items.get(r.product_id)
            if not it:
                raise HTTPException(400, f"product {r.product_id} is not on this order")
            remaining = it.ordered_quantity - it.received_quantity
            if r.quantity > remaining + 1e-9:
                raise HTTPException(409, f"cannot receive {r.quantity:g} of product {r.product_id}: only {remaining:g} outstanding")
            it.received_quantity += r.quantity
            db.add(m.InventoryMovement(product_id=r.product_id, movement_type="purchase_receipt", quantity_change=r.quantity,
                                       reference_type="purchase_order", reference_id=po.id, created_by=created_by))
        fully = all(abs(i.ordered_quantity - i.received_quantity) < 1e-9 for i in po.items)
        po.status = "received" if fully else "partially_received"
        if fully:
            po.received_at = datetime.utcnow().replace(microsecond=0)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(po)
    return po


# ---------------------------------------------------------------- adjustments
def adjust_stock(db: Session, data, created_by="demo-user") -> m.InventoryMovement:
    if data.movement_type not in m.MOVEMENT_TYPES or data.movement_type in ("sale", "purchase_receipt"):
        raise HTTPException(400, "movement_type must be one of adjustment, customer_return, supplier_return, write_off, opening_balance")
    if not db.get(m.Product, data.product_id):
        raise HTTPException(404, "product not found")
    if on_hand(db, data.product_id) + data.quantity_change < 0:
        raise HTTPException(409, "adjustment would make stock negative")
    mv = m.InventoryMovement(product_id=data.product_id, movement_type=data.movement_type, quantity_change=data.quantity_change,
                             reference_type="manual", reason=data.reason, created_by=created_by)
    db.add(mv); db.commit(); db.refresh(mv)
    return mv
