import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ["DATABASE_URL"] = "sqlite://"          # in-memory database for every test session
os.environ["ARTIFACTS_DIR"] = str(BACKEND / "tests" / "_artifacts")

from sqlalchemy.pool import StaticPool  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import database  # noqa: E402

database.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
database.SessionLocal = sessionmaker(bind=database.engine, autoflush=False, expire_on_commit=False)

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app import models as m  # noqa: E402


@pytest.fixture()
def client():
    database.Base.metadata.drop_all(database.engine)
    database.init_db(database.engine)
    app.dependency_overrides[database.get_db] = lambda: (yield database.SessionLocal())
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def db():
    return database.SessionLocal()


@pytest.fixture()
def catalogue(client):
    cat = client.post("/api/categories", json={"name": "Beverages"}).json()
    sup = client.post("/api/suppliers", json={"name": "Demo Supplier", "lead_time_days": 4, "email": "x@example.com", "phone": "+91 1234"}).json()
    prod = client.post("/api/products", json={"sku": "T-001", "name": "Water 1L", "category_id": cat["id"], "supplier_id": sup["id"], "purchase_cost": 9,
                                              "selling_price": 15, "lead_time_days": 3, "pack_size": 12}).json()
    client.post("/api/inventory/adjustments", json={"product_id": prod["id"], "quantity_change": 100, "movement_type": "opening_balance", "reason": "opening stock"})
    return {"category": cat, "supplier": sup, "product": prod}
