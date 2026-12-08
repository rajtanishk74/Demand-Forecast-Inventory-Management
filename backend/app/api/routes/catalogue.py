from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app import models as m, schemas as s
from app.db.database import get_db
from app.services import inventory as inv

router = APIRouter()


def product_out(p: m.Product, oh: dict, inc: dict) -> s.ProductOut:
    o = s.ProductOut.model_validate(p)
    o.category_name = p.category.name if p.category else None
    o.supplier_name = p.supplier.name if p.supplier else None
    o.on_hand, o.incoming = oh.get(p.id, 0.0), inc.get(p.id, 0.0)
    o.margin_warning = p.selling_price < p.purchase_cost
    return o


# ---------------------------------------------------------------- categories
@router.get("/categories", response_model=list[s.CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    counts = dict(db.query(m.Product.category_id, func.count()).group_by(m.Product.category_id).all())
    out = []
    for c in db.query(m.Category).order_by(m.Category.name):
        o = s.CategoryOut.model_validate(c); o.product_count = counts.get(c.id, 0); out.append(o)
    return out


@router.post("/categories", response_model=s.CategoryOut, status_code=201)
def create_category(data: s.CategoryIn, db: Session = Depends(get_db)):
    if db.query(m.Category).filter(func.lower(m.Category.name) == data.name.lower()).first():
        raise HTTPException(409, "category name already exists")
    c = m.Category(**data.model_dump()); db.add(c); db.commit(); db.refresh(c)
    return s.CategoryOut.model_validate(c)


@router.delete("/categories/{category_id}", status_code=204)
def deactivate_category(category_id: int, db: Session = Depends(get_db)):
    c = db.get(m.Category, category_id)
    if not c:
        raise HTTPException(404, "category not found")
    if db.query(m.Product).filter(m.Product.category_id == category_id).count():
        c.is_active = False; db.commit()        # referenced by products: deactivate instead of delete
        return
    db.delete(c); db.commit()


# ---------------------------------------------------------------- suppliers
@router.get("/suppliers", response_model=list[s.SupplierOut])
def list_suppliers(db: Session = Depends(get_db)):
    return db.query(m.Supplier).order_by(m.Supplier.name).all()


@router.post("/suppliers", response_model=s.SupplierOut, status_code=201)
def create_supplier(data: s.SupplierIn, db: Session = Depends(get_db)):
    sup = m.Supplier(**data.model_dump()); db.add(sup); db.commit(); db.refresh(sup)
    return sup


@router.put("/suppliers/{supplier_id}", response_model=s.SupplierOut)
def update_supplier(supplier_id: int, data: s.SupplierIn, db: Session = Depends(get_db)):
    sup = db.get(m.Supplier, supplier_id)
    if not sup:
        raise HTTPException(404, "supplier not found")
    for k, v in data.model_dump().items():
        setattr(sup, k, v)
    db.commit(); db.refresh(sup)
    return sup


# ---------------------------------------------------------------- products
@router.get("/products")
def list_products(db: Session = Depends(get_db), q: str | None = None, category_id: int | None = None, include_inactive: bool = False,
                  sort: str = "sku", page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)):
    query = db.query(m.Product)
    if not include_inactive:
        query = query.filter(m.Product.is_active.is_(True))
    if q:
        query = query.filter(or_(m.Product.sku.ilike(f"%{q}%"), m.Product.name.ilike(f"%{q}%")))
    if category_id:
        query = query.filter(m.Product.category_id == category_id)
    col = {"sku": m.Product.sku, "name": m.Product.name, "price": m.Product.selling_price, "cost": m.Product.purchase_cost}.get(sort, m.Product.sku)
    total = query.count()
    rows = query.order_by(col).offset((page - 1) * page_size).limit(page_size).all()
    oh, inc = inv.on_hand_map(db), inv.incoming_map(db)
    return {"total": total, "page": page, "page_size": page_size, "items": [product_out(p, oh, inc) for p in rows]}


@router.post("/products", response_model=s.ProductOut, status_code=201)
def create_product(data: s.ProductIn, db: Session = Depends(get_db)):
    if db.query(m.Product).filter(func.lower(m.Product.sku) == data.sku.lower()).first():
        raise HTTPException(409, f"SKU '{data.sku}' already exists")
    if not db.get(m.Category, data.category_id):
        raise HTTPException(400, "category_id does not exist")
    if data.supplier_id and not db.get(m.Supplier, data.supplier_id):
        raise HTTPException(400, "supplier_id does not exist")
    p = m.Product(**data.model_dump()); db.add(p); db.commit(); db.refresh(p)
    return product_out(p, {}, {})


@router.get("/products/{product_id}", response_model=s.ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(m.Product, product_id)
    if not p:
        raise HTTPException(404, "product not found")
    return product_out(p, inv.on_hand_map(db, [product_id]), inv.incoming_map(db))


@router.put("/products/{product_id}", response_model=s.ProductOut)
def update_product(product_id: int, data: s.ProductIn, db: Session = Depends(get_db)):
    p = db.get(m.Product, product_id)
    if not p:
        raise HTTPException(404, "product not found")
    dup = db.query(m.Product).filter(func.lower(m.Product.sku) == data.sku.lower(), m.Product.id != product_id).first()
    if dup:
        raise HTTPException(409, f"SKU '{data.sku}' already exists")
    for k, v in data.model_dump().items():
        setattr(p, k, v)
    db.commit(); db.refresh(p)
    return product_out(p, inv.on_hand_map(db, [product_id]), inv.incoming_map(db))


@router.delete("/products/{product_id}", status_code=204)
def deactivate_product(product_id: int, db: Session = Depends(get_db)):
    """Products with history are deactivated, never deleted, so historical reports stay intact."""
    p = db.get(m.Product, product_id)
    if not p:
        raise HTTPException(404, "product not found")
    has_history = db.query(m.SaleItem).filter(m.SaleItem.product_id == product_id).first() or \
        db.query(m.InventoryMovement).filter(m.InventoryMovement.product_id == product_id).first()
    if has_history:
        p.is_active = False
    else:
        db.delete(p)
    db.commit()
