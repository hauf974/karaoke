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
DEFAULT_PROCESSING_LOCATION: ProcessingLocation = "local"
DEFAULT_AUDIO_EFFECTS_ENABLED = False


class SettingsRead(BaseModel):
    processing_location: ProcessingLocation
    audio_effects_enabled: bool


class SettingsUpdate(BaseModel):
    processing_location: ProcessingLocation | None = None
    audio_effects_enabled: bool | None = None


def _read_bool(session: Session, key: str, default: bool) -> bool:
    row = session.get(KeyValue, key)
    return default if row is None else row.value == "true"


def read_settings(session: Session) -> SettingsRead:
    row = session.get(KeyValue, "processing_location")
    value = row.value if row is not None else DEFAULT_PROCESSING_LOCATION
    return SettingsRead(
        processing_location=value,
        audio_effects_enabled=_read_bool(
            session, "audio_effects_enabled", DEFAULT_AUDIO_EFFECTS_ENABLED
        ),
    )


@router.get("", response_model=SettingsRead)
def get_settings_values(session: Session = Depends(get_session)) -> SettingsRead:
    return read_settings(session)


@router.put("", response_model=SettingsRead)
def update_settings_values(
    payload: SettingsUpdate, session: Session = Depends(get_session)
) -> SettingsRead:
    changed = False
    if payload.processing_location is not None:
        session.merge(KeyValue(key="processing_location", value=payload.processing_location))
        changed = True
    if payload.audio_effects_enabled is not None:
        session.merge(
            KeyValue(
                key="audio_effects_enabled",
                value="true" if payload.audio_effects_enabled else "false",
            )
        )
        changed = True
    if changed:
        session.commit()
    return read_settings(session)
