"""Backend tests from specification section 14."""


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_product_validation_and_duplicate_sku(client, catalogue):
    cat = catalogue["category"]["id"]
    r = client.post("/api/products", json={"sku": "t-001", "name": "Dup", "category_id": cat, "purchase_cost": 1, "selling_price": 2})
    assert r.status_code == 409
    r = client.post("/api/products", json={"sku": "T-002", "name": "Neg", "category_id": cat, "purchase_cost": -1, "selling_price": 2})
    assert r.status_code == 422
    r = client.post("/api/products", json={"sku": "T-003", "name": "Loss leader", "category_id": cat, "purchase_cost": 10, "selling_price": 8})
    assert r.status_code == 201 and r.json()["margin_warning"] is True       # allowed but flagged


def test_sale_reduces_stock(client, catalogue):
    pid = catalogue["product"]["id"]
    r = client.post("/api/sales", json={"items": [{"product_id": pid, "quantity": 30, "discount": 5}]})
    assert r.status_code == 201
    assert r.json()["total_amount"] == 30 * 15 - 5                           # computed on the server
    assert client.get(f"/api/products/{pid}").json()["on_hand"] == 70


def test_sale_rolls_back_when_stock_insufficient(client, catalogue):
    pid = catalogue["product"]["id"]
    r = client.post("/api/sales", json={"items": [{"product_id": pid, "quantity": 60}, {"product_id": pid, "quantity": 50}]})
    assert r.status_code == 409
    assert client.get(f"/api/products/{pid}").json()["on_hand"] == 100         # nothing changed
    assert client.get("/api/sales").json()["total"] == 0


def test_purchase_receipt_and_partial_receipt(client, catalogue):
    pid, sid = catalogue["product"]["id"], catalogue["supplier"]["id"]
    po = client.post("/api/purchase-orders", json={"supplier_id": sid, "items": [{"product_id": pid, "ordered_quantity": 48}]}).json()
    assert po["status"] == "ordered"
    assert client.get(f"/api/products/{pid}").json()["on_hand"] == 100         # ordering does not change stock
    assert client.get(f"/api/products/{pid}").json()["incoming"] == 48
    r = client.post(f"/api/purchase-orders/{po['id']}/receive", json={"items": [{"product_id": pid, "quantity": 20}]})
    assert r.json()["status"] == "partially_received"
    assert client.get(f"/api/products/{pid}").json()["on_hand"] == 120
    r = client.post(f"/api/purchase-orders/{po['id']}/receive", json={"items": [{"product_id": pid, "quantity": 40}]})
    assert r.status_code == 409                                                 # more than outstanding
    r = client.post(f"/api/purchase-orders/{po['id']}/receive", json={"items": [{"product_id": pid, "quantity": 28}]})
    assert r.json()["status"] == "received" and r.json()["received_at"]
    assert client.get(f"/api/products/{pid}").json()["on_hand"] == 148


def test_adjustment_requires_reason(client, catalogue):
    pid = catalogue["product"]["id"]
    r = client.post("/api/inventory/adjustments", json={"product_id": pid, "quantity_change": -5, "reason": ""})
    assert r.status_code == 422
    r = client.post("/api/inventory/adjustments", json={"product_id": pid, "quantity_change": -5, "movement_type": "write_off", "reason": "damaged"})
    assert r.status_code == 201
    ledger = client.get(f"/api/inventory/{pid}/ledger").json()
    assert ledger[0]["movement_type"] == "write_off" and ledger[0]["reason"] == "damaged"


def test_forecast_handles_missing_and_insufficient_history(client, catalogue):
    pid = catalogue["product"]["id"]
    r = client.post("/api/forecasts/generate", json={"product_id": pid, "horizon": 7})
    body = r.json()
    assert r.status_code == 200 and body["is_baseline_fallback"] and body["warning"] and len(body["points"]) == 7
    assert all(p["predicted_units"] >= 0 for p in body["points"])
    assert client.post("/api/forecasts/generate", json={"product_id": pid, "horizon": 10}).status_code == 422
    assert client.post("/api/forecasts/generate", json={"product_id": 999, "horizon": 7}).status_code == 404


def test_csv_import_preview_and_commit(client, catalogue):
    csv = "date,sku,quantity,unit_price\n2025-01-01,T-001,5,15\n2025-01-01,T-001,3,15\n2025-01-02,T-001,abc,15\n2025-01-03,NOPE,1,\n2025-01-04,T-001,4,\n"
    r = client.post("/api/imports/sales/preview", files={"file": ("s.csv", csv, "text/csv")})
    body = r.json()
    assert body["valid_rows"] == 2 and body["error_rows"] == 3
    assert any("duplicate" in e["error"] for e in body["errors"]) and any("unknown SKU" in e["error"] for e in body["errors"])
    r = client.post("/api/imports/sales/commit", files={"file": ("s.csv", csv, "text/csv")})
    assert r.json()["sales_created"] == 2 and r.json()["error_rows"] == 3
    r = client.post("/api/imports/sales/preview", files={"file": ("s.csv", csv, "text/csv")})
    assert r.json()["valid_rows"] == 0                                          # second import detects already-imported rows
    assert client.get("/api/reports/sales.csv").status_code == 200


def test_recommendation_explains_inputs(client, catalogue):
    pid = catalogue["product"]["id"]
    client.post("/api/inventory/adjustments", json={"product_id": pid, "quantity_change": -95, "movement_type": "write_off", "reason": "almost out"})
    rows = client.get("/api/inventory/recommendations").json()
    r = next(x for x in rows if x["product_id"] == pid)
    assert r["on_hand"] == 5 and "reorder_point_formula" in r["explanation"] and r["explanation"]["service_level"] == 0.95
    assert client.get("/api/reports/recommendations.csv").status_code == 200
    s = client.put("/api/settings", json={"service_level": 0.99}).json()
    assert s["service_level"] == 0.99
