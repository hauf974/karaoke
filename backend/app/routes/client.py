import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..evening_service import can_still_accept, estimate_queue_end
from ..history import most_played
from ..lyrics_index import search_lyrics
from ..models import (
    Evening,
    ImportChannel,
    ImportJob,
    ImportStatus,
    QueueEntry,
    QueueStatus,
    Singer,
    Track,
    TrackStatus,
)
from ..models.tracks import fold
from ..queue import (
    DuplicateTrackError,
    QueueLimitError,
    add_to_queue,
    find_singer_by_device,
    get_open_evening,
    register_client_singer,
)
from .admin_settings import SettingsRead, read_settings
from .library import TrackSummary, search_library

router = APIRouter(prefix="/client", tags=["client"])

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]

# Statuts qui comptent encore comme « en attente » pour le client (section 2) :
# une chanson déjà en train de jouer n'est plus dans sa propre liste.
_MINE_QUEUE_STATUSES = (QueueStatus.WAITING, QueueStatus.ON_HOLD)
_OPEN_REQUEST_STATUSES = (ImportStatus.PENDING, ImportStatus.RUNNING)


def _ensure_device_id(request: Request) -> str:
    device_id = request.session.get("device_id")
    if not device_id:
        device_id = uuid.uuid4().hex
        request.session["device_id"] = device_id
    return device_id


@dataclass
class ClientContext:
    evening: Evening
    singer: Singer
    settings: SettingsRead
    device_id: str


def require_client(
    request: Request, session: Session = Depends(get_session)
) -> ClientContext:
    settings = read_settings(session)
    if not settings.autonomous_mode:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail={"code": "not_autonomous"}
        )
    evening = get_open_evening(session)
    if evening is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "no_evening"})
    device_id = request.session.get("device_id")
    singer = find_singer_by_device(session, evening, device_id) if device_id else None
    if singer is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail={"code": "not_registered"}
        )
    return ClientContext(evening=evening, singer=singer, settings=settings, device_id=device_id)


class ClientStateRead(BaseModel):
    autonomous_mode: bool
    evening_open: bool
    accepting: bool
    registered: bool
    singer_name: str | None


def _client_state(session: Session, device_id: str | None) -> ClientStateRead:
    settings = read_settings(session)
    evening = get_open_evening(session)
    accepting = False
    registered = False
    singer_name = None
    if evening is not None:
        estimated_end = estimate_queue_end(
            session, evening, inter_song_wait_seconds=settings.inter_song_wait_seconds
        )
        accepting = can_still_accept(evening, estimated_end)
        if device_id:
            singer = find_singer_by_device(session, evening, device_id)
            if singer is not None:
                registered = True
                singer_name = singer.name
    return ClientStateRead(
        autonomous_mode=settings.autonomous_mode,
        evening_open=evening is not None,
        accepting=accepting,
        registered=registered,
        singer_name=singer_name,
    )


@router.get("/state", response_model=ClientStateRead)
def get_state(request: Request, session: Session = Depends(get_session)) -> ClientStateRead:
    """Sans auth : c'est la route qui dit au client ce qu'il peut faire (section 2).

    Jamais de code de session dans la réponse (section 4) : seulement de quoi
    décider d'afficher le formulaire d'inscription, la recherche, ou la page de
    statu quo.
    """
    device_id = _ensure_device_id(request)
    return _client_state(session, device_id)


class JoinPayload(BaseModel):
    code: Code
    name: Name


@router.post("/join", response_model=ClientStateRead, status_code=status.HTTP_201_CREATED)
def post_join(
    payload: JoinPayload, request: Request, session: Session = Depends(get_session)
) -> ClientStateRead:
    device_id = _ensure_device_id(request)
    settings = read_settings(session)
    if not settings.autonomous_mode:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail={"code": "not_autonomous"}
        )
    evening = get_open_evening(session)
    if evening is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "no_evening"})
    if payload.code.strip().upper() != evening.session_code:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={"code": "wrong_code"})
    register_client_singer(session, evening, device_id=device_id, name=payload.name)
    session.commit()
    return _client_state(session, device_id)


@router.get("/tracks", response_model=list[TrackSummary])
def search_tracks(
    q: str = Query(""),
    limit: int = Query(20, ge=1, le=50),
    ctx: ClientContext = Depends(require_client),
    session: Session = Depends(get_session),
) -> list[TrackSummary]:
    """Même recherche que la télécommande (section 5), sans les pistes « à vérifier »."""
    tracks = search_library(
        session, q=q, limit=limit, exclude_statuses=(TrackStatus.TO_CHECK,)
    )
    return [TrackSummary.from_track(track) for track in tracks]


@router.get("/lyrics-search", response_model=list[TrackSummary])
def get_lyrics_search(
    q: str = Query(""),
    limit: int = Query(20, ge=1, le=50),
    ctx: ClientContext = Depends(require_client),
    session: Session = Depends(get_session),
) -> list[TrackSummary]:
    """Même recherche dans les paroles que la télécommande, sans les pistes « à vérifier »."""
    tracks = search_lyrics(session, q=q, limit=limit, exclude_statuses=(TrackStatus.TO_CHECK,))
    return [TrackSummary.from_track(track) for track in tracks]


@router.get("/most-played", response_model=list[TrackSummary])
def get_most_played(
    limit: int = Query(20, ge=1, le=50),
    ctx: ClientContext = Depends(require_client),
    session: Session = Depends(get_session),
) -> list[TrackSummary]:
    """Même classement que la télécommande, sans les pistes « à vérifier »."""
    tracks = most_played(session, limit=limit, exclude_statuses=(TrackStatus.TO_CHECK,))
    return [TrackSummary.from_track(track) for track in tracks]


class ClientQueueEntryRead(BaseModel):
    id: int
    status: QueueStatus
    track_id: int
    artist: str
    title: str
    duration_seconds: float


def _read_client_entry(session: Session, entry: QueueEntry) -> ClientQueueEntryRead:
    track = session.get(Track, entry.track_id)
    return ClientQueueEntryRead(
        id=entry.id,
        status=entry.status,
        track_id=entry.track_id,
        artist=track.artist if track is not None else "",
        title=track.title if track is not None else "",
        duration_seconds=track.duration_seconds if track is not None else 0.0,
    )


class AddToQueuePayload(BaseModel):
    track_id: int


@router.post(
    "/queue", response_model=ClientQueueEntryRead, status_code=status.HTTP_201_CREATED
)
def post_queue(
    payload: AddToQueuePayload,
    ctx: ClientContext = Depends(require_client),
    session: Session = Depends(get_session),
) -> ClientQueueEntryRead:
    estimated_end = estimate_queue_end(
        session, ctx.evening, inter_song_wait_seconds=ctx.settings.inter_song_wait_seconds
    )
    if not can_still_accept(ctx.evening, estimated_end):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail={"code": "evening_full"}
        )
    try:
        entry = add_to_queue(
            session,
            ctx.evening,
            track_id=payload.track_id,
            singer=ctx.singer,
            limit=ctx.settings.queue_limit_per_singer,
            auto_sort=ctx.settings.queue_auto_sort_on_add,
        )
    except DuplicateTrackError:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": "duplicate_track"}
        )
    except QueueLimitError:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "queue_limit", "limit": ctx.settings.queue_limit_per_singer},
        )
    session.commit()
    return _read_client_entry(session, entry)


def _find_duplicate_request(session: Session, *, artist: str, title: str) -> ImportJob | None:
    """Fusion des demandes en doublon (section 5) : évite de traiter deux fois

    le même artiste et titre, comparés sans accent ni casse.
    """
    target_artist = fold(artist)
    target_title = fold(title)
    candidates = session.scalars(
        select(ImportJob).where(ImportJob.status.in_(_OPEN_REQUEST_STATUSES))
    )
    for job in candidates:
        if job.artist and job.title and fold(job.artist) == target_artist and fold(job.title) == target_title:
            return job
    return None


class RequestCreate(BaseModel):
    artist: Name
    title: Name


class ClientRequestRead(BaseModel):
    id: int
    artist: str | None
    title: str | None


@router.post(
    "/requests", response_model=ClientRequestRead, status_code=status.HTTP_201_CREATED
)
def post_request(
    payload: RequestCreate,
    ctx: ClientContext = Depends(require_client),
    session: Session = Depends(get_session),
) -> ClientRequestRead:
    existing_track = session.scalars(
        select(Track).where(
            Track.artist_folded == fold(payload.artist),
            Track.title_folded == fold(payload.title),
        )
    ).first()
    if existing_track is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "track_exists", "track_id": existing_track.id},
        )
    duplicate = _find_duplicate_request(session, artist=payload.artist, title=payload.title)
    if duplicate is not None:
        return ClientRequestRead(
            id=duplicate.id, artist=duplicate.artist, title=duplicate.title
        )
    job = ImportJob(
        artist=payload.artist,
        title=payload.title,
        status=ImportStatus.PENDING,
        channel=ImportChannel.CLIENT,
        requested_by_device_id=ctx.device_id,
    )
    session.add(job)
    session.commit()
    return ClientRequestRead(id=job.id, artist=job.artist, title=job.title)


class ClientMineRead(BaseModel):
    queue: list[ClientQueueEntryRead]
    requests: list[ClientRequestRead]


@router.get("/mine", response_model=ClientMineRead)
def get_mine(
    ctx: ClientContext = Depends(require_client), session: Session = Depends(get_session)
) -> ClientMineRead:
    """Mes titres en attente et mes demandes en cours, sans rang ni estimation de

    temps (section 2) : le client ne voit jamais la file globale.
    """
    entries = session.scalars(
        select(QueueEntry).where(
            QueueEntry.evening_id == ctx.evening.id,
            QueueEntry.singer_id == ctx.singer.id,
            QueueEntry.status.in_(_MINE_QUEUE_STATUSES),
        )
    ).all()
    queue = [_read_client_entry(session, entry) for entry in entries]
    requests = session.scalars(
        select(ImportJob).where(
            ImportJob.requested_by_device_id == ctx.device_id,
            ImportJob.status.in_(_OPEN_REQUEST_STATUSES),
        )
    ).all()
    return ClientMineRead(
        queue=queue,
        requests=[
            ClientRequestRead(id=job.id, artist=job.artist, title=job.title)
            for job in requests
        ],
    )
