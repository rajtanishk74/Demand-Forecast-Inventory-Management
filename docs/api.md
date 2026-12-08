# API

Interactive docs: `http://localhost:8000/docs` (Swagger) once the server runs. All routes are under `/api`.

| Method | Route | Purpose |
|---|---|---|
| GET | /health | liveness |
| GET/PUT | /settings | planning parameters (service level, ordering cost, holding rate, review period, demand window, excess cover) |
| GET/POST | /categories, DELETE /categories/{id} | categories (deactivated when referenced) |
| GET/POST/PUT | /suppliers | suppliers |
| GET/POST | /products, GET/PUT/DELETE /products/{id} | products with search, filter, sort, pagination; delete = deactivate when history exists |
| GET/POST | /sales, GET /sales/{id} | sales with line items; stock checked and reduced atomically |
| GET/POST | /purchase-orders, POST /purchase-orders/{id}/receive, /cancel | purchase orders; stock increases only on receipt |
| GET | /inventory, /inventory/{id}/ledger | stock table with status, append-only ledger |
| POST | /inventory/adjustments | manual movement with mandatory reason |
| GET | /inventory/recommendations | explainable reorder recommendations |
| GET | /dashboard/summary, /sales-trend, /top-products, /stock-alerts, /stock-by-category, /recent-activity | dashboard data |
| GET | /analytics/profit?level=product|category | revenue, COGS, gross profit |
| POST | /forecasts/generate, GET /forecasts/{product_id}?horizon=7|15|30 | forecast for a product |
| GET | /forecasts, /forecasts/model-runs, /forecasts/{id}/metrics | stored forecasts and model comparison |
| GET | /imports/sales/template, POST /imports/sales/preview, /commit | CSV import with row-level errors |
| GET | /reports/sales.csv, /inventory.csv, /recommendations.csv | exports |

Errors return `{"detail": "..."}` with 400/404/409/413/422 codes; unhandled errors return a generic 500 without a stack trace.
