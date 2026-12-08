from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas as s
from app.db.database import get_db
from app.services.settings import get_settings, update_settings

router = APIRouter()


@router.get("/settings", response_model=s.SettingsOut)
def read(db: Session = Depends(get_db)):
    return get_settings(db)


@router.put("/settings", response_model=s.SettingsOut)
def write(data: s.SettingsIn, db: Session = Depends(get_db)):
    return update_settings(db, data.model_dump())
