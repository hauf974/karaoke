from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..db import get_session
from ..models import Track, TrackSource, TrackStatus

router = APIRouter(
    prefix="/admin/library",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


class TrackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    artist: str
    title: str
    duration_seconds: float
    vocal_path: str
    instrumental_path: str
    lyrics_path: str | None
    status: TrackStatus
    source: TrackSource
    created_at: datetime


@router.get("", response_model=list[TrackRead])
def list_tracks(session: Session = Depends(get_session)) -> list[Track]:
    query = select(Track).order_by(Track.artist, Track.title, Track.id)
    return list(session.scalars(query))


@router.post("/upload")
def upload_bundle() -> None:
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Envoi de bundle pas encore disponible.",
    )
