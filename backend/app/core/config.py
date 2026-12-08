"""Application settings. Values come from environment variables (see .env.example); nothing secret is needed for the demo."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]           # repository root
BACKEND = ROOT / "backend"
ARTIFACTS_DIR = Path(os.getenv("ARTIFACTS_DIR", ROOT / "artifacts"))
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BACKEND / 'demo.db'}")
FRONTEND_DIR = ROOT / "frontend"
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
APP_NAME = "Demand Forecasting & Inventory Optimization - Demo"
APP_VERSION = "0.1.0-demo"
MIN_HISTORY_DAYS_FOR_ML = 60      # below this a labelled baseline forecast is returned instead of the ML model
HOLDOUT_DAYS = 28                 # chronological test window used for model comparison

# default planning parameters; editable at runtime through /api/settings and stored in the `settings` table
DEFAULT_SETTINGS = {
    "service_level": 0.95,            # drives the z-score in the safety-stock formula
    "ordering_cost": 150.0,           # cost per purchase order (currency units), for EOQ
    "holding_cost_rate": 0.20,        # annual holding cost as a fraction of unit purchase cost, for EOQ
    "review_period_days": 7,          # how often replenishment is reviewed; target stock covers lead time + review period
    "demand_window_days": 28,         # window used for average / std-dev of daily demand
    "excess_cover_days": 60,          # on-hand covering more than this many days of demand is flagged as excess
}
