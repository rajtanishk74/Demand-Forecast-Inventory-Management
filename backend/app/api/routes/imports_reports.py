"""CSV import (preview + commit) and CSV report exports."""
import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app import models as m, schemas as s
from app.db.database import get_db
from app.services import analytics, inventory as inv
from app.services.recommendations import build_recommendations
from app.services.settings import get_settings

router = APIRouter()
REQUIRED = ["date", "sku", "quantity"]
OPTIONAL = ["unit_price", "promotion", "store"]
MAX_BYTES = 5 * 1024 * 1024


def _parse(db: Session, content: bytes) -> dict:
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "file larger than 5 MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "file must be UTF-8 encoded CSV")
    reader = csv.DictReader(io.StringIO(text))
    cols = [c.strip().lower() for c in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in cols]
    if missing:
        raise HTTPException(400, f"missing required column(s): {missing}; expected {REQUIRED} + optional {OPTIONAL}")
    skus = {p.sku.lower(): p for p in db.query(m.Product).all()}
    valid, errors, seen = [], [], set()
    existing = {(d, pid) for d, pid in db.query(m.Sale.sold_at, m.SaleItem.product_id).join(m.SaleItem).filter(m.Sale.source == "import").all()}
    for n, raw in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        try:
            d = datetime.strptime(row["date"][:10], "%Y-%m-%d")
        except ValueError:
            errors.append({"row": n, "error": f"date '{row.get('date')}' is not YYYY-MM-DD"}); continue
        p = skus.get(row["sku"].lower())
        if not p:
            errors.append({"row": n, "error": f"unknown SKU '{row['sku']}'"}); continue
        try:
            qty = float(row["quantity"])
            if qty < 0:
                raise ValueError
        except ValueError:
            errors.append({"row": n, "error": f"quantity '{row['quantity']}' must be a non-negative number"}); continue
        price = None
        if row.get("unit_price"):
            try:
                price = float(row["unit_price"])
            except ValueError:
                errors.append({"row": n, "error": f"unit_price '{row['unit_price']}' is not a number"}); continue
        key = (d.date(), p.id)
        if key in seen:                                   # duplicate rule: same date + SKU inside the file
            errors.append({"row": n, "error": f"duplicate date+SKU in file ({row['date']}, {p.sku})"}); continue
        if (d, p.id) in existing:                        # or already imported earlier
            errors.append({"row": n, "error": f"date+SKU already imported ({row['date']}, {p.sku})"}); continue
        seen.add(key)
        valid.append({"row": n, "date": d.date().isoformat(), "sku": p.sku, "product_id": p.id, "quantity": qty, "unit_price": price if price is not None else p.selling_price,
                      "promotion": row.get("promotion", ""), "store": row.get("store", "")})
    return {"valid_rows": len(valid), "error_rows": len(errors), "errors": errors[:200], "preview": valid[:50], "_valid": valid}


@router.get("/imports/sales/template")
def template():
    body = "date,sku,quantity,unit_price,promotion,store\n2025-01-01,FMCG-001,24,20,0,main\n2025-01-02,FMCG-001,30,18,1,main\n"
    return StreamingResponse(iter([body]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=sales_import_template.csv"})


@router.post("/imports/sales/preview")
async def preview(file: UploadFile = File(...), db: Session = Depends(get_db)):
    res = _parse(db, await file.read()); res.pop("_valid")
    return res


@router.post("/imports/sales/commit")
async def commit(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Imports valid rows as historical sales (one sale per date). Invalid rows are reported, never silently dropped.
    Historical rows do not enforce the stock check; record an opening-balance adjustment afterwards if needed."""
    res = _parse(db, await file.read())
    rows = res.pop("_valid")
    by_date: dict[str, list] = {}
    for r in rows:
        by_date.setdefault(r["date"], []).append(r)
    created = 0
    for d, items in sorted(by_date.items()):
        data = s.SaleIn(sold_at=datetime.fromisoformat(d), customer_reference="csv import",
                        items=[s.SaleItemIn(product_id=i["product_id"], quantity=i["quantity"], unit_price=i["unit_price"]) for i in items if i["quantity"] > 0])
        if data.items:
            inv.create_sale(db, data, created_by="import", source="import", enforce_stock=False); created += 1
    return {"imported_rows": len(rows), "sales_created": created, "error_rows": res["error_rows"], "errors": res["errors"]}


def _csv(rows: list[dict], name: str):
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})


@router.get("/reports/sales.csv")
def sales_csv(db: Session = Depends(get_db), days: int | None = None):
    df = analytics.sales_items_frame(db, days)
    rows = df.drop(columns=["day"]).to_dict("records") if not df.empty else []
    return _csv(rows, "sales_report.csv")


@router.get("/reports/inventory.csv")
def inventory_csv(db: Session = Depends(get_db)):
    return _csv(analytics.stock_table(db, get_settings(db)), "inventory_report.csv")


@router.get("/reports/recommendations.csv")
def recommendations_csv(db: Session = Depends(get_db)):
    rows = [{k: v for k, v in r.items() if k != "explanation"} for r in build_recommendations(db, get_settings(db), persist=False)]
    return _csv(rows, "reorder_recommendations.csv")
