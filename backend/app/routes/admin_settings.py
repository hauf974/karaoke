from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..db import get_session
from ..models import KeyValue

router = APIRouter(
    prefix="/admin/settings",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)

ProcessingLocation = Literal["server", "local"]
DEFAULT_PROCESSING_LOCATION: ProcessingLocation = "server"


class SettingsRead(BaseModel):
    processing_location: ProcessingLocation


class SettingsUpdate(BaseModel):
    processing_location: ProcessingLocation | None = None


def read_settings(session: Session) -> SettingsRead:
    row = session.get(KeyValue, "processing_location")
    value = row.value if row is not None else DEFAULT_PROCESSING_LOCATION
    return SettingsRead(processing_location=value)


@router.get("", response_model=SettingsRead)
def get_settings_values(session: Session = Depends(get_session)) -> SettingsRead:
    return read_settings(session)


@router.put("", response_model=SettingsRead)
def update_settings_values(
    payload: SettingsUpdate, session: Session = Depends(get_session)
) -> SettingsRead:
    if payload.processing_location is not None:
        session.merge(
            KeyValue(key="processing_location", value=payload.processing_location)
        )
        session.commit()
    return read_settings(session)
