from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..auth import require_remote
from ..db import get_session
from ..models import ImportChannel
from ..song_requests import SongRequestCreate, SongRequestRead, submit_song_request

router = APIRouter(
    prefix="/remote",
    tags=["remote"],
    dependencies=[Depends(require_remote)],
)


@router.post(
    "/requests", response_model=SongRequestRead, status_code=status.HTTP_201_CREATED
)
def post_request(
    payload: SongRequestCreate, session: Session = Depends(get_session)
) -> SongRequestRead:
    """« Faire une demande d'ajout » depuis la télécommande (section 5) : canal

    animateur, mêmes règles que le client (fusion des doublons, refus d'un titre
    déjà en bibliothèque), sans soirée ouverte requise : une demande prépare
    aussi les soirées suivantes.
    """
    return submit_song_request(session, payload, channel=ImportChannel.ANIMATOR)
