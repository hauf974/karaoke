from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..db import get_session
from ..models import ImportChannel, ImportJob, ImportStatus

router = APIRouter(
    prefix="/admin/imports",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
Url = Annotated[str, StringConstraints(strip_whitespace=True, max_length=512)]


class ImportCreate(BaseModel):
    youtube_url: Url | None = None
    artist: Text | None = None
    title: Text | None = None
    channel: ImportChannel = ImportChannel.ADMIN

    @model_validator(mode="after")
    def check_reference(self) -> "ImportCreate":
        self.youtube_url = self.youtube_url or None
        self.artist = self.artist or None
        self.title = self.title or None
        if self.youtube_url:
            if not self.youtube_url.startswith(("http://", "https://")):
                raise ValueError("youtube_url doit être une adresse http ou https")
            return self
        if not (self.artist and self.title):
            raise ValueError("Indiquer une URL, ou à la fois l'artiste et le titre")
        return self


class ImportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    youtube_url: str | None
    artist: str | None
    title: str | None
    status: ImportStatus
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    track_id: int | None
    channel: ImportChannel
    assigned_agent_id: str | None
    locked_until: datetime | None
    attempts: int


@router.post("", response_model=ImportRead, status_code=status.HTTP_201_CREATED)
def create_import(
    payload: ImportCreate, session: Session = Depends(get_session)
) -> ImportJob:
    job = ImportJob(
        youtube_url=payload.youtube_url,
        artist=payload.artist,
        title=payload.title,
        status=ImportStatus.PENDING,
        channel=payload.channel,
    )
    session.add(job)
    session.commit()
    return job


@router.get("", response_model=list[ImportRead])
def list_imports(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
) -> list[ImportJob]:
    query = (
        select(ImportJob)
        .order_by(ImportJob.created_at.desc(), ImportJob.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(session.scalars(query))


@router.get("/{import_id}", response_model=ImportRead)
def get_import(import_id: int, session: Session = Depends(get_session)) -> ImportJob:
    job = session.get(ImportJob, import_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return job
