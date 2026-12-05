from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session

from ..auth import require_remote
from ..db import get_session
from ..models import ImportChannel
from ..song_requests import TrackAlreadyInLibrary, create_song_request

router = APIRouter(
    prefix="/remote",
    tags=["remote"],
    dependencies=[Depends(require_remote)],
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class RemoteRequestCreate(BaseModel):
    artist: Name
    title: Name


class RemoteRequestRead(BaseModel):
    id: int
    artist: str | None
    title: str | None


@router.post(
    "/requests", response_model=RemoteRequestRead, status_code=status.HTTP_201_CREATED
)
def post_request(
    payload: RemoteRequestCreate, session: Session = Depends(get_session)
) -> RemoteRequestRead:
    """« Faire une demande d'ajout » depuis la télécommande (section 5) : canal

    animateur, mêmes règles que le client (fusion des doublons, refus d'un titre
    déjà en bibliothèque), sans soirée ouverte requise : une demande prépare
    aussi les soirées suivantes.
    """
    try:
        job = create_song_request(
            session,
            artist=payload.artist,
            title=payload.title,
            channel=ImportChannel.ANIMATOR,
        )
    except TrackAlreadyInLibrary as exists:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "track_exists", "track_id": exists.track_id},
        )
    session.commit()
    return RemoteRequestRead(id=job.id, artist=job.artist, title=job.title)
