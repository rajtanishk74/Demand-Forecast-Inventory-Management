# AI-Based Demand Forecasting & Inventory Optimization - Demo

A working **demo prototype** of a decision-support system for an FMCG distributor or retail store:
record sales and purchases against a stock ledger, forecast product demand for 7 / 15 / 30 days with
baseline and machine-learning models validated chronologically, and turn the forecast into explainable
reorder recommendations (safety stock, reorder point, EOQ, suggested order quantity).

This is the MVP scope from the project specification (section 20), built as a lightweight demo rather
than the full React + PostgreSQL application: one FastAPI backend with SQLite, a dependency-free
single-page frontend served by the same process, and a seeded synthetic dataset. No authentication:
it is a **single-user local prototype**, and every number in it is **demo data**.

![Dashboard](docs/screenshots/dashboard.png)

## What it answers

| Question | Where | How |
|---|---|---|
| What did I sell? | Dashboard, Sales, Analytics | sales with server-computed totals, daily / weekly / monthly trends, gross profit by product and category |
| What am I likely to sell? | Demand Forecast | per-product 7/15/30-day forecast from the selected model, with holdout MAE / RMSE / WAPE and a labelled baseline fallback when history is short |
| What stock do I have? | Inventory, Purchase Orders | append-only stock ledger (opening balance, sale, receipt, return, adjustment, write-off), stock status, days of cover |
| What should I reorder, and why? | Reorder Recommendations | SS = Z sigma sqrt(L), ROP = D L + SS, EOQ, Q = max(0, target - inventory position) rounded to pack size, every formula shown with its numbers |

## Quick start

```bash
git clone https://github.com/rajtanishk74/Demand-Forecast-Inventory-Management.git
cd Demand-Forecast-Inventory-Management
pip install -r backend/requirements.txt

python scripts/seed_demo_data.py --reset   # 16 products, 4 suppliers, 15 months of daily demo sales
python scripts/train_models.py             # compares 5 models on a 28-day chronological holdout, stores the best
python scripts/generate_forecasts.py       # 7/15/30-day forecasts for every product (feeds recommendations)

cd backend && uvicorn app.main:app --reload   # open http://localhost:8000  (API docs at /docs)
```

Tests (16, covering stock consistency, rollback, partial receipt, CSV import, leakage, chronological split, metrics):

```bash
cd backend && pytest -q
```

Reset the demo at any time with `python scripts/seed_demo_data.py --reset`.

## Deploy on Render (free tier)

The repository includes a [render.yaml](render.yaml) blueprint, so the demo can be put online without
any code changes:

1. Sign in at https://render.com and connect your GitHub account.
2. Click **New +** -> **Blueprint**, choose this repository and click **Apply**.
3. Wait for the build (about 5 minutes: it installs dependencies, seeds the demo data, trains the models
   and generates the forecasts, see `scripts/render_build.sh`), then open the `onrender.com` URL.

Free-tier behaviour to expect: the service sleeps after 15 minutes without traffic and takes up to a
minute to wake; the disk is not persistent, so sales, purchases and settings entered in the live demo
are reset to the seeded state on every deploy or restart. That is fine for a demo; for real use attach
a managed PostgreSQL database and set `DATABASE_URL`.

## Demo-data model comparison

`train_models.py` output on the seeded data (last 28 days of every product held out, never shuffled):

| model | MAE | RMSE | WAPE % |
|---|---|---|---|
| naive_last | 8.41 | 14.64 | 26.1 |
| seasonal_naive_7 | 8.63 | 15.04 | 26.7 |
| moving_average_7 | 6.80 | 12.46 | 21.1 |
| **hist_gradient_boosting** (selected) | **6.43** | **11.98** | **19.9** |
| random_forest | 6.68 | 12.05 | 20.7 |

These describe synthetic data only. Forecasts are estimates, not guarantees, and no prediction intervals
are displayed because none are implemented.

<p align="center">
<img src="docs/screenshots/forecast.png" width="49%"> <img src="docs/screenshots/recommendations.png" width="49%">
</p>

## Architecture

```
frontend/ (static HTML + JS + Chart.js)  --REST-->  backend/app (FastAPI)
                                                     |- api/routes      catalogue, transactions, inventory, dashboard, forecasts, imports/reports, settings
                                                     |- services        inventory ledger (transactional), analytics, recommendations, settings
                                                     |- forecasting     features (leakage-safe), models, train (chronological CV), predict, inventory_math
                                                     |- models.py       SQLAlchemy star of products / sales / purchase orders / inventory_movements / forecasts / model_runs
                                                     '- SQLite demo.db (DATABASE_URL switches to PostgreSQL)   artifacts/*.joblib (trained models)
```

Rules enforced in the backend: totals are computed server-side; a sale that would make stock negative
is rejected and nothing is written; stock rises only when goods are received; adjustments need a reason;
CSV rows with errors are reported, never silently dropped; the frontend never touches the database.

## Repository layout

```
backend/app/            FastAPI application (see docs/api.md)
backend/tests/          pytest suites: API/inventory and forecasting/ML
frontend/               index.html, app.js, styles.css (served at /)
scripts/                seed_demo_data.py, train_models.py, generate_forecasts.py
data/demo/              CSV import template
artifacts/              trained model files (ignored by git, created by train_models.py)
docs/                   api.md, ml-methodology.md, screenshots/
```

## What is deliberately left out of the demo

Authentication and roles, PostgreSQL + Alembic migrations, the React/Vite frontend, background
training jobs, multi-store stock, prediction intervals, automatic supplier ordering. The specification
document in the capstone brief describes the full system; this repository demonstrates the core
analytics and inventory logic end to end so that it can be extended phase by phase.

## License

MIT
