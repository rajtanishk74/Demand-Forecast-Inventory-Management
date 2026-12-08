from sqlalchemy.orm import Session

from app.core.config import DEFAULT_SETTINGS
from app.models import Setting


def get_settings(db: Session) -> dict:
    stored = {s.key: s.value for s in db.query(Setting).all()}
    out = {**DEFAULT_SETTINGS, **stored}
    for k in ("review_period_days", "demand_window_days", "excess_cover_days"):
        out[k] = int(out[k])
    return out


def update_settings(db: Session, changes: dict) -> dict:
    for k, v in changes.items():
        if v is None or k not in DEFAULT_SETTINGS:
            continue
        row = db.get(Setting, k)
        if row:
            row.value = float(v)
        else:
            db.add(Setting(key=k, value=float(v)))
    db.commit()
    return get_settings(db)
