from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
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
    bypass_reliability_check: bool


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


class ImportBatchCreate(BaseModel):
    items: list[ImportCreate] = Field(min_length=1, max_length=100)


@router.post("/batch", response_model=list[ImportRead], status_code=status.HTTP_201_CREATED)
def create_import_batch(
    payload: ImportBatchCreate, session: Session = Depends(get_session)
) -> list[ImportJob]:
    """Lots de demandes hors soirée (section 9) : toujours sous le canal `batch`,

    quel que soit le canal indiqué pour chaque entrée (section 9, simplification
    assumée : un lot est toujours un lot, le canal d'origine individuel n'a pas
    de sens ici).
    """
    jobs = [
        ImportJob(
            youtube_url=item.youtube_url,
            artist=item.artist,
            title=item.title,
            status=ImportStatus.PENDING,
            channel=ImportChannel.BATCH,
        )
        for item in payload.items
    ]
    session.add_all(jobs)
    session.commit()
    return jobs


@router.get("", response_model=list[ImportRead])
def list_imports(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status_filter: ImportStatus | None = Query(None, alias="status"),
    channel: ImportChannel | None = Query(None),
    session: Session = Depends(get_session),
) -> list[ImportJob]:
    query = select(ImportJob).order_by(ImportJob.created_at.desc(), ImportJob.id.desc())
    if status_filter is not None:
        query = query.where(ImportJob.status == status_filter)
    if channel is not None:
        query = query.where(ImportJob.channel == channel)
    return list(session.scalars(query.limit(limit).offset(offset)))


@router.get("/{import_id}", response_model=ImportRead)
def get_import(import_id: int, session: Session = Depends(get_session)) -> ImportJob:
    job = session.get(ImportJob, import_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return job


def _get_job_or_404(import_id: int, session: Session) -> ImportJob:
    job = session.get(ImportJob, import_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return job


_RETRYABLE = (ImportStatus.ERROR, ImportStatus.TO_CHECK)
_BLOCKABLE = (ImportStatus.PENDING, ImportStatus.ERROR, ImportStatus.TO_CHECK)


@router.post("/{import_id}/retry", response_model=ImportRead)
def retry_import(import_id: int, session: Session = Depends(get_session)) -> ImportJob:
    """« Relancer » (section 9). Forcer une demande à vérifier revient à poser

    `bypass_reliability_check` : l'administrateur a confirmé que la vidéo est
    la bonne malgré l'échec du contrôle automatique.
    """
    job = _get_job_or_404(import_id, session)
    if job.status not in _RETRYABLE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Cette demande ne peut pas être relancée dans son état actuel",
        )
    if job.status == ImportStatus.TO_CHECK:
        job.bypass_reliability_check = True
    job.status = ImportStatus.PENDING
    job.error_message = None
    job.assigned_agent_id = None
    job.locked_until = None
    job.alerted = False
    session.commit()
    return job


@router.post("/{import_id}/block", response_model=ImportRead)
def block_import(import_id: int, session: Session = Depends(get_session)) -> ImportJob:
    """« Bloquer » (section 9) : met en pause, récupérable par « débloquer »."""
    job = _get_job_or_404(import_id, session)
    if job.status not in _BLOCKABLE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Cette demande ne peut pas être bloquée dans son état actuel",
        )
    job.status = ImportStatus.BLOCKED
    job.assigned_agent_id = None
    job.locked_until = None
    session.commit()
    return job


@router.post("/{import_id}/unblock", response_model=ImportRead)
def unblock_import(import_id: int, session: Session = Depends(get_session)) -> ImportJob:
    job = _get_job_or_404(import_id, session)
    if job.status != ImportStatus.BLOCKED:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Cette demande n'est pas bloquée")
    job.status = ImportStatus.PENDING
    session.commit()
    return job


@router.delete("/{import_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_import(import_id: int, session: Session = Depends(get_session)) -> None:
    """« Retirer » (section 9) : suppression définitive."""
    job = _get_job_or_404(import_id, session)
    session.delete(job)
    session.commit()
