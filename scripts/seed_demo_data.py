"""Create (or reset) the DEMO DATA set: 16 generic FMCG products, 4 categories, 4 suppliers, 15 months of
daily sales with weekly seasonality, promotions, trend and a few stockout episodes, opening balances and
open purchase orders. Deterministic: numpy default_rng(7). Nothing here is real business data.

    python scripts/seed_demo_data.py            # seed (fails if data already exists)
    python scripts/seed_demo_data.py --reset    # wipe and re-seed
"""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app import models as m  # noqa: E402
from app.db.database import Base, SessionLocal, engine, init_db  # noqa: E402

SEED = 7
DAYS = 455                      # about 15 months of history
END = date(2025, 12, 31)        # last day of demo history

CATEGORIES = ["Beverages", "Biscuits & Snacks", "Cooking Essentials", "Household Care"]
SUPPLIERS = [("Northline Distributors", "Rakesh Verma", "+91 98100 11111", "orders@northline.example", 4),
             ("Valley Foods Pvt Ltd", "Priya Nair", "+91 98100 22222", "supply@valleyfoods.example", 6),
             ("EverClean Supplies", "Imran Shaikh", "+91 98100 33333", "sales@everclean.example", 7),
             ("Sunrise Agro Traders", "Meena Joshi", "+91 98100 44444", "hello@sunriseagro.example", 10)]
# sku, name, category, supplier, unit, pack, cost, price, lead, base daily demand, weekend uplift, trend/yr, promo frequency
PRODUCTS = [
    ("FMCG-001", "Packaged Drinking Water 1 L", 0, 0, "bottle", 12, 9.0, 15.0, 3, 95, 1.25, 0.12, 0.05),
    ("FMCG-002", "Packaged Drinking Water 500 ml", 0, 0, "bottle", 24, 5.0, 10.0, 3, 70, 1.30, 0.10, 0.05),
    ("FMCG-003", "Cola 750 ml", 0, 0, "bottle", 12, 28.0, 40.0, 4, 42, 1.45, 0.05, 0.10),
    ("FMCG-004", "Mango Juice 1 L", 0, 1, "carton", 6, 72.0, 99.0, 6, 18, 1.20, 0.08, 0.08),
    ("FMCG-005", "Glucose Biscuits 100 g", 1, 1, "packet", 24, 7.5, 10.0, 5, 110, 1.10, 0.03, 0.04),
    ("FMCG-006", "Cream Biscuits 150 g", 1, 1, "packet", 12, 18.0, 25.0, 5, 38, 1.15, 0.04, 0.06),
    ("FMCG-007", "Potato Chips 50 g", 1, 1, "packet", 20, 14.0, 20.0, 5, 64, 1.40, 0.06, 0.08),
    ("FMCG-008", "Salted Peanuts 200 g", 1, 3, "packet", 10, 32.0, 45.0, 8, 12, 1.30, 0.00, 0.03),
    ("FMCG-009", "Sunflower Oil 1 L", 2, 3, "bottle", 12, 118.0, 140.0, 10, 22, 1.05, 0.02, 0.05),
    ("FMCG-010", "Basmati Rice 5 kg", 2, 3, "bag", 4, 410.0, 480.0, 10, 6, 1.10, 0.03, 0.03),
    ("FMCG-011", "Wheat Flour 10 kg", 2, 3, "bag", 4, 330.0, 385.0, 10, 8, 1.05, 0.01, 0.02),
    ("FMCG-012", "Iodised Salt 1 kg", 2, 3, "packet", 24, 16.0, 22.0, 8, 25, 1.00, 0.00, 0.01),
    ("FMCG-013", "Dishwash Bar 200 g", 3, 2, "piece", 24, 11.0, 15.0, 7, 30, 1.05, 0.02, 0.04),
    ("FMCG-014", "Laundry Detergent 1 kg", 3, 2, "packet", 12, 92.0, 120.0, 7, 14, 1.10, 0.04, 0.06),
    ("FMCG-015", "Floor Cleaner 1 L", 3, 2, "bottle", 12, 76.0, 99.0, 7, 9, 1.08, 0.05, 0.05),
    ("FMCG-016", "Toilet Cleaner 500 ml", 3, 2, "bottle", 12, 58.0, 79.0, 7, 7, 1.05, 0.03, 0.05),
]
# planned stockout episodes (sku index, start offset from END in days, length) - sales are zero during them
STOCKOUTS = [(2, 40, 4), (6, 120, 3), (9, 75, 6), (13, 200, 5)]
SEASON_PEAK_MONTHS = {0: 5, 1: 5, 2: 5, 3: 4}      # summer peak for beverages (category -> month)


def demand_curve(rng, p, cat, n):
    base, uplift, trend, promo_p = p[9], p[10], p[11], p[12]
    days = [END - timedelta(days=n - 1 - i) for i in range(n)]
    y = np.zeros(n)
    promo = np.zeros(n, dtype=int)
    for i, d in enumerate(days):
        level = base * (1 + trend * i / 365)
        if d.weekday() >= 5:
            level *= uplift
        if d.weekday() == 4:
            level *= 1 + (uplift - 1) / 2
        if cat in SEASON_PEAK_MONTHS:
            level *= 1 + 0.30 * np.cos((d.month - SEASON_PEAK_MONTHS[cat]) / 12 * 2 * np.pi)
        if d.month == 10 and d.day >= 15 or d.month == 11 and d.day <= 5:          # festive season
            level *= 1.20
        if rng.random() < promo_p:
            promo[i] = 1
        if promo[i]:
            level *= 1.6
        y[i] = max(0, rng.normal(level, 0.18 * level + 0.5))
    return days, np.round(y), promo


def seed(reset: bool = False):
    init_db()
    db = SessionLocal()
    if db.query(m.Product).count():
        if not reset:
            print("database already contains data; use --reset to wipe and re-seed"); return
        db.close(); Base.metadata.drop_all(engine); init_db(); db = SessionLocal()
    rng = np.random.default_rng(SEED)
    cats = [m.Category(name=c, description="Demo category") for c in CATEGORIES]
    sups = [m.Supplier(name=n, contact_person=c, phone=ph, email=e, lead_time_days=lt, address="Demo address", notes="Demo supplier") for n, c, ph, e, lt in SUPPLIERS]
    db.add_all(cats + sups); db.flush()
    prods = []
    for p in PRODUCTS:
        prods.append(m.Product(sku=p[0], name=p[1], category_id=cats[p[2]].id, supplier_id=sups[p[3]].id, unit=p[4], pack_size=p[5],
                               purchase_cost=p[6], selling_price=p[7], lead_time_days=p[8], description="Demo product (synthetic)"))
    db.add_all(prods); db.flush()

    # daily sales history
    curves = {}
    for idx, p in enumerate(PRODUCTS):
        days, y, promo = demand_curve(rng, p, p[2], DAYS)
        for s_idx, off, ln in STOCKOUTS:
            if s_idx == idx:
                y[DAYS - off: DAYS - off + ln] = 0
        curves[idx] = (days, y, promo)
    total_sold = np.zeros(len(PRODUCTS))
    sale_no = 0
    for i in range(DAYS):
        day = curves[0][0][i]
        items = [(idx, curves[idx][1][i], curves[idx][2][i]) for idx in range(len(PRODUCTS)) if curves[idx][1][i] > 0]
        if not items:
            continue
        sale_no += 1
        sold_at = datetime.combine(day, datetime.min.time()).replace(hour=18)
        sale = m.Sale(transaction_number=f"SAL-{sale_no:06d}", sold_at=sold_at, source="demo", customer_reference="daily POS summary (demo)")
        db.add(sale); db.flush()
        total = 0.0
        for idx, qty, promo in items:
            p, prod = PRODUCTS[idx], prods[idx]
            price = round(p[7] * (0.9 if promo else 1.0), 2)
            line = round(qty * price, 2); total += line
            db.add(m.SaleItem(sale_id=sale.id, product_id=prod.id, quantity=float(qty), unit_price=price, discount=0.0, unit_cost=p[6], line_total=line))
            db.add(m.InventoryMovement(product_id=prod.id, movement_type="sale", quantity_change=-float(qty), reference_type="sale", reference_id=sale.id, created_at=sold_at, created_by="demo-seed"))
            total_sold[idx] += qty
        sale.total_amount = round(total, 2)
    # opening balances dated before the history, sized so that current stock shows a mix of healthy / low / excess / stockout
    start = curves[0][0][0]
    cover_days = [18, 25, 2, 40, 20, 12, 0, 90, 14, 30, 110, 60, 22, 9, 35, 5]      # days of demand left on hand today
    for idx, prod in enumerate(prods):
        avg = curves[idx][1][-28:].mean()
        opening = float(total_sold[idx] + round(avg * cover_days[idx]))
        db.add(m.InventoryMovement(product_id=prod.id, movement_type="opening_balance", quantity_change=opening, reference_type="manual",
                                   reason="Opening stock (demo)", created_at=datetime.combine(start - timedelta(days=1), datetime.min.time()), created_by="demo-seed"))
    # a write-off and a customer return in the ledger
    db.add(m.InventoryMovement(product_id=prods[3].id, movement_type="write_off", quantity_change=-6, reference_type="manual", reason="Expired cartons (demo)",
                               created_at=datetime.combine(END - timedelta(days=9), datetime.min.time()), created_by="demo-seed"))
    db.add(m.InventoryMovement(product_id=prods[13].id, movement_type="customer_return", quantity_change=2, reference_type="manual", reason="Damaged pack returned (demo)",
                               created_at=datetime.combine(END - timedelta(days=3), datetime.min.time()), created_by="demo-seed"))
    # purchase orders: one received, one partially received, one open
    po_specs = [("received", 0, [(0, 600), (1, 480)], 12), ("partially_received", 1, [(4, 480), (6, 200)], 4), ("ordered", 3, [(9, 24), (10, 20), (11, 96)], 1)]
    for n, (status, sup, lines, age) in enumerate(po_specs, start=1):
        ordered_at = datetime.combine(END - timedelta(days=age), datetime.min.time()).replace(hour=10)
        po = m.PurchaseOrder(purchase_number=f"PO-{n:06d}", supplier_id=sups[sup].id, status=status, ordered_at=ordered_at,
                             expected_delivery_at=END - timedelta(days=age) + timedelta(days=SUPPLIERS[sup][4]),
                             received_at=ordered_at + timedelta(days=5) if status == "received" else None, created_by="demo-seed")
        db.add(po); db.flush()
        for idx, qty in lines:
            received = qty if status == "received" else (qty // 2 if status == "partially_received" else 0)
            db.add(m.PurchaseOrderItem(purchase_order_id=po.id, product_id=prods[idx].id, ordered_quantity=qty, received_quantity=received, unit_cost=PRODUCTS[idx][6]))
            if received:
                db.add(m.InventoryMovement(product_id=prods[idx].id, movement_type="purchase_receipt", quantity_change=received, reference_type="purchase_order",
                                           reference_id=po.id, created_at=ordered_at + timedelta(days=3), created_by="demo-seed"))
    db.commit()
    print(f"seeded demo data: {len(prods)} products, {sale_no} daily sales records, history {start} to {END}")
    db.close()


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
