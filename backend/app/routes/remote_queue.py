from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_remote
from ..db import get_session
from ..evening_service import (
    NoSongToSwapError,
    advance_evening,
    current_entry,
    wait_current,
)
from ..models import Evening, QueueEntry, QueueStatus, Singer, Track, TrackStatus
from ..playback import PlaybackHub
from ..song_requests import Name
from ..queue import (
    DuplicateTrackError,
    QueueLimitError,
    QueueChangedError,
    add_to_queue,
    apply_order,
    change_singer,
    get_or_create_singer,
    hold,
    ordered_queue,
    pick_next,
    postpone,
    remove,
    restore_pins,
    resume,
    songs_sung_counts,
    unpin_all,
)
from .admin_settings import read_settings
from .remote_evening import require_open_evening

router = APIRouter(
    prefix="/remote",
    tags=["remote"],
    dependencies=[Depends(require_remote)],
)


class SingerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class QueueEntryRead(BaseModel):
    id: int
    status: QueueStatus
    pinned: bool
    requested_at: datetime
    singer_id: int
    singer_name: str
    track_id: int
    artist: str
    title: str
    duration_seconds: float


class SingerPayload(BaseModel):
    # Un des prénoms de la soirée ou un nouveau nom (section 2, mode animateur).
    # Nettoyé des espaces, puis refusé s'il est vide (422).
    singer_name: Name


class AddToQueuePayload(SingerPayload):
    track_id: int


def _limit_error(limit: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=f"Ce chanteur a déjà {limit} chansons en attente",
    )


def _read(session: Session, entry: QueueEntry) -> QueueEntryRead:
    singer = session.get(Singer, entry.singer_id)
    track = session.get(Track, entry.track_id)
    return QueueEntryRead(
        id=entry.id,
        status=entry.status,
        pinned=entry.manual_position is not None,
        requested_at=entry.requested_at,
        singer_id=entry.singer_id,
        singer_name=singer.name if singer is not None else "",
        track_id=entry.track_id,
        artist=track.artist if track is not None else "",
        title=track.title if track is not None else "",
        duration_seconds=track.duration_seconds if track is not None else 0.0,
    )


def _get_entry(session: Session, evening_id: int, entry_id: int) -> QueueEntry:
    entry = session.get(QueueEntry, entry_id)
    if entry is None or entry.evening_id != evening_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entrée inconnue")
    return entry


@router.get("/singers", response_model=list[SingerSummary])
def get_singers(session: Session = Depends(get_session)) -> list[SingerSummary]:
    evening = require_open_evening(session)
    singers = session.scalars(
        select(Singer).where(Singer.evening_id == evening.id).order_by(Singer.name)
    ).all()
    return [SingerSummary.model_validate(singer) for singer in singers]


@router.get("/queue", response_model=list[QueueEntryRead])
def get_queue(session: Session = Depends(get_session)) -> list[QueueEntryRead]:
    evening = require_open_evening(session)
    return [_read(session, entry) for entry in ordered_queue(session, evening)]


class NextUpRead(BaseModel):
    queue_entry_id: int
    track_id: int
    artist: str
    title: str
    singer_name: str


@router.get("/queue/next", response_model=NextUpRead | None)
def get_queue_next(session: Session = Depends(get_session)) -> NextUpRead | None:
    """Piste que choisirait un enchaînement maintenant (bloc E, préchargement ; bloc F, « À suivre »)."""
    evening = require_open_evening(session)
    next_entry = pick_next(session, evening)
    if next_entry is None:
        return None
    read = _read(session, next_entry)
    return NextUpRead(
        queue_entry_id=read.id,
        track_id=read.track_id,
        artist=read.artist,
        title=read.title,
        singer_name=read.singer_name,
    )


@router.post(
    "/queue", response_model=QueueEntryRead, status_code=status.HTTP_201_CREATED
)
def post_queue(
    payload: AddToQueuePayload, session: Session = Depends(get_session)
) -> QueueEntryRead:
    evening = require_open_evening(session)
    settings = read_settings(session)
    singer = get_or_create_singer(session, evening, payload.singer_name)
    try:
        entry = add_to_queue(
            session,
            evening,
            track_id=payload.track_id,
            singer=singer,
            limit=settings.queue_limit_per_singer,
            auto_sort=settings.queue_auto_sort_on_add,
        )
    except DuplicateTrackError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ce titre est déjà chanté ou déjà en attente ce soir",
        )
    except QueueLimitError:
        session.rollback()
        raise _limit_error(settings.queue_limit_per_singer)
    session.commit()
    return _read(session, entry)


@router.get("/queue/current", response_model=QueueEntryRead | None)
def get_queue_current(session: Session = Depends(get_session)) -> QueueEntryRead | None:
    """Chanson en cours (carte « En cours » de la télécommande), ou rien."""
    evening = require_open_evening(session)
    entry = current_entry(session, evening)
    return _read(session, entry) if entry is not None else None


@router.put("/queue/{entry_id}/singer", response_model=QueueEntryRead)
def put_singer(
    entry_id: int, payload: SingerPayload, session: Session = Depends(get_session)
) -> QueueEntryRead:
    """Modifie le chanteur d'une entrée, avec la même identité qu'à l'ajout."""
    evening = require_open_evening(session)
    entry = _get_entry(session, evening.id, entry_id)
    limit = read_settings(session).queue_limit_per_singer
    singer = get_or_create_singer(session, evening, payload.singer_name)
    try:
        change_singer(session, evening, entry, singer, limit=limit)
    except QueueLimitError:
        session.rollback()
        raise _limit_error(limit)
    session.commit()
    return _read(session, entry)


@router.delete("/queue/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_queue_entry(entry_id: int, session: Session = Depends(get_session)) -> None:
    evening = require_open_evening(session)
    entry = _get_entry(session, evening.id, entry_id)
    remove(entry)
    session.commit()


@router.post("/queue/{entry_id}/hold", response_model=QueueEntryRead)
def post_hold(entry_id: int, session: Session = Depends(get_session)) -> QueueEntryRead:
    evening = require_open_evening(session)
    entry = _get_entry(session, evening.id, entry_id)
    hold(entry)
    session.commit()
    return _read(session, entry)


@router.post("/queue/{entry_id}/resume", response_model=QueueEntryRead)
def post_resume(entry_id: int, session: Session = Depends(get_session)) -> QueueEntryRead:
    evening = require_open_evening(session)
    entry = _get_entry(session, evening.id, entry_id)
    resume(entry)
    session.commit()
    return _read(session, entry)


@router.post("/queue/{entry_id}/postpone", response_model=QueueEntryRead)
def post_postpone(entry_id: int, session: Session = Depends(get_session)) -> QueueEntryRead:
    evening = require_open_evening(session)
    entry = _get_entry(session, evening.id, entry_id)
    postpone(entry)
    session.commit()
    return _read(session, entry)


@router.post("/queue/{entry_id}/report", status_code=status.HTTP_204_NO_CONTENT)
def post_report(entry_id: int, session: Session = Depends(get_session)) -> None:
    """Chanson défectueuse (section 8) : retirée de la file, piste à vérifier."""
    evening = require_open_evening(session)
    entry = _get_entry(session, evening.id, entry_id)
    track = session.get(Track, entry.track_id)
    if track is not None:
        track.status = TrackStatus.TO_CHECK
    remove(entry)
    session.commit()


class AdvanceResult(BaseModel):
    track_id: int | None
    queue_entry_id: int | None


class WaitPayload(BaseModel):
    # Protège du double déclenchement (écran et bouton, ou deux écrans) :
    # si fourni et différent de la chanson actuellement en cours, la route
    # ne fait rien et répond 409 plutôt que de consommer une deuxième entrée.
    expected_entry_id: int | None = None


class AdvancePayload(WaitPayload):
    # La télécommande sans chanson en cours : 409 si une chanson a démarré
    # entre-temps (écran ou autre appareil), plutôt que de la terminer.
    expect_idle: bool = False
    # Le bouton « Chanson suivante » de la télécommande force toujours le
    # passage (respect_stop_flag=False, valeur par défaut). L'écran, au
    # contraire, respecte le drapeau d'arrêt différé à la fin naturelle
    # d'une chanson (bloc E).
    respect_stop_flag: bool = False


def _check_expected_entry(
    session: Session, evening: Evening, expected_entry_id: int | None
) -> None:
    if expected_entry_id is None:
        return
    current = current_entry(session, evening)
    if current is None or current.id != expected_entry_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La chanson en cours a déjà changé",
        )


@router.post("/queue/advance", response_model=AdvanceResult)
async def post_advance(
    request: Request,
    payload: AdvancePayload | None = Body(default=None),
    session: Session = Depends(get_session),
) -> AdvanceResult:
    evening = require_open_evening(session)
    payload = payload or AdvancePayload()
    _check_expected_entry(session, evening, payload.expected_entry_id)
    if payload.expect_idle and current_entry(session, evening) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Une chanson a démarré entre-temps",
        )
    hub: PlaybackHub = request.app.state.playback
    next_entry = await advance_evening(
        session, evening, hub, respect_stop_flag=payload.respect_stop_flag
    )
    return AdvanceResult(
        track_id=next_entry.track_id if next_entry else None,
        queue_entry_id=next_entry.id if next_entry else None,
    )


@router.post("/queue/wait", response_model=AdvanceResult)
async def post_wait(
    request: Request,
    payload: WaitPayload | None = Body(default=None),
    session: Session = Depends(get_session),
) -> AdvanceResult:
    """« Attendre » : renvoie la chanson qui vient de démarrer à sa place."""
    evening = require_open_evening(session)
    _check_expected_entry(session, evening, payload.expected_entry_id if payload else None)
    hub: PlaybackHub = request.app.state.playback
    try:
        started = await wait_current(session, evening, hub)
    except NoSongToSwapError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Il faut une chanson en cours et une chanson suivante",
        )
    return AdvanceResult(track_id=started.track_id, queue_entry_id=started.id)


class PinRead(BaseModel):
    entry_id: int
    position: int = Field(ge=0)


class AutoSortResult(BaseModel):
    # À renvoyer tel quel à `/queue/auto-sort/undo` pour annuler.
    previous_pins: list[PinRead]
    queue: list[QueueEntryRead]


class UndoAutoSortPayload(BaseModel):
    pins: list[PinRead]


@router.post("/queue/auto-sort", response_model=AutoSortResult)
def post_auto_sort(session: Session = Depends(get_session)) -> AutoSortResult:
    evening = require_open_evening(session)
    previous = unpin_all(ordered_queue(session, evening))
    session.commit()
    return AutoSortResult(
        previous_pins=[
            PinRead(entry_id=entry_id, position=position) for entry_id, position in previous
        ],
        queue=[_read(session, entry) for entry in ordered_queue(session, evening)],
    )


@router.post("/queue/auto-sort/undo", response_model=list[QueueEntryRead])
def post_undo_auto_sort(
    payload: UndoAutoSortPayload, session: Session = Depends(get_session)
) -> list[QueueEntryRead]:
    evening = require_open_evening(session)
    restore_pins(
        ordered_queue(session, evening), [(pin.entry_id, pin.position) for pin in payload.pins]
    )
    session.commit()
    return [_read(session, entry) for entry in ordered_queue(session, evening)]


class OrderPayload(BaseModel):
    # File telle que l'animateur la voyait au moment du dépôt, dans l'ordre.
    expected_ids: list[int]
    # Épinglages voulus : l'entrée déplacée et les entrées déjà épinglées,
    # à leur rang affiché.
    pins: list[PinRead]

    @model_validator(mode="after")
    def _consistent(self) -> "OrderPayload":
        entry_ids = [pin.entry_id for pin in self.pins]
        positions = [pin.position for pin in self.pins]
        if len(set(self.expected_ids)) != len(self.expected_ids):
            raise ValueError("identifiant en double dans expected_ids")
        if len(set(entry_ids)) != len(entry_ids) or len(set(positions)) != len(positions):
            raise ValueError("identifiant ou rang en double dans pins")
        if not set(entry_ids) <= set(self.expected_ids) or any(
            position >= len(self.expected_ids) for position in positions
        ):
            raise ValueError("épinglage hors de la file affichée")
        return self


@router.put("/queue/order", response_model=list[QueueEntryRead])
def put_order(
    payload: OrderPayload, session: Session = Depends(get_session)
) -> list[QueueEntryRead]:
    """Réordonnancement atomique : tous les épinglages dans une transaction,
    refusé (409) si la file a changé depuis l'affichage."""
    evening = require_open_evening(session)
    try:
        order = apply_order(
            ordered_queue(session, evening),
            payload.expected_ids,
            [(pin.entry_id, pin.position) for pin in payload.pins],
            songs_sung_counts(session, evening),
        )
    except QueueChangedError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="La file a changé entre-temps"
        )
    session.commit()
    return [_read(session, entry) for entry in order]
