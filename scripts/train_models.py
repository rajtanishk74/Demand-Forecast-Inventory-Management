"""Train and compare forecasting models on the sales history in the database, then store the selected run.

    python scripts/train_models.py [--holdout 28]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.db.database import SessionLocal, init_db  # noqa: E402
from app.forecasting.train import train_and_store  # noqa: E402

if __name__ == "__main__":
    holdout = int(sys.argv[sys.argv.index("--holdout") + 1]) if "--holdout" in sys.argv else 28
    init_db()
    db = SessionLocal()
    res = train_and_store(db, holdout_days=holdout)
    print(json.dumps(res, indent=2))
    print(f"\nselected model: {res['selected']}  (version {res['version']})")
