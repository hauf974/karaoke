from datetime import datetime

import shutil
import tempfile
from pathlib import Path

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..bundle import BundleError, check_audio, extract_bundle
from ..config import Settings, get_settings
from ..db import get_session
from ..models import ImportJob, ImportStatus, Track, TrackSource, TrackStatus
from ..slug import slugify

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


@router.post("/upload", response_model=TrackRead, status_code=status.HTTP_201_CREATED)
def upload_bundle(
    bundle: UploadFile,
    job_id: Annotated[int | None, Form()] = None,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Track:
    if job_id is not None and session.get(ImportJob, job_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Demande introuvable")
    library = settings.library_dir
    library.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".upload-", dir=library))
    final_directory: Path | None = None
    try:
        try:
            metadata, has_lyrics = extract_bundle(bundle.file, staging / "content")
            duration = check_audio(staging / "content", metadata)
        except BundleError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))

        relative = Path(slugify(metadata.artist)) / slugify(metadata.title)
        final_directory = library / relative
        if final_directory.exists():
            raise HTTPException(
                status.HTTP_409_CONFLICT, detail="Ce titre existe déjà dans la bibliothèque"
            )
        final_directory.parent.mkdir(parents=True, exist_ok=True)
        (staging / "content" / "metadata.json").unlink()
        (staging / "content").rename(final_directory)

        track = Track(
            artist=metadata.artist,
            title=metadata.title,
            duration_seconds=duration,
            vocal_path=str(relative / "vocal.opus"),
            instrumental_path=str(relative / "instrumental.opus"),
            lyrics_path=str(relative / "lyrics.lrc") if has_lyrics else None,
            status=TrackStatus.READY if has_lyrics else TrackStatus.LYRICS_MISSING,
            source=TrackSource.LOCAL_BUNDLE,
        )
        session.add(track)
        try:
            if job_id is not None:
                session.flush()
                job = session.get(ImportJob, job_id)
                job.track_id = track.id
                job.status = ImportStatus.DONE if has_lyrics else ImportStatus.LYRICS_MISSING
                job.error_message = None
                job.assigned_agent_id = None
                job.locked_until = None
            session.commit()
        except Exception:
            session.rollback()
            shutil.rmtree(final_directory, ignore_errors=True)
            raise
        return track
    finally:
        shutil.rmtree(staging, ignore_errors=True)
