import secrets
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .history import record_play
from .models import Evening, EveningStatus, QueueEntry, QueueStatus, Track
from .models.base import utcnow
from .playback import LoadCommand, PauseCommand, PlaybackHub, PlayCommand, StopCommand
from .queue import (
    get_open_evening,
    mark_done,
    mark_playing,
    ordered_queue,
    pick_next,
    pin_first,
)

# Le karaoké ne démarre jamais avant 20 h et l'établissement ferme à 2 h :
# 12 heures après l'ouverture couvre toute soirée réelle (section 11).
EVENING_MAX_HOURS = 12


class EveningAlreadyOpenError(Exception):
    """Une seule soirée peut être ouverte à la fois (section 10)."""


def generate_session_code() -> str:
    return secrets.token_hex(4).upper()


def open_evening(session: Session, *, end_time: datetime | None = None) -> Evening:
    if get_open_evening(session) is not None:
        raise EveningAlreadyOpenError()
    evening = Evening(session_code=generate_session_code(), end_time=end_time)
    session.add(evening)
    session.flush()
    return evening


def close_evening(evening: Evening) -> None:
    evening.status = EveningStatus.CLOSED
    evening.closed_at = utcnow()


def close_expired_evenings(
    session_factory: sessionmaker[Session], now: datetime | None = None
) -> int:
    """Clôture automatique des soirées ouvertes depuis plus de douze heures."""
    now = now or utcnow()
    threshold = now - timedelta(hours=EVENING_MAX_HOURS)
    with session_factory() as session:
        evenings = session.scalars(
            select(Evening).where(
                Evening.status == EveningStatus.OPEN, Evening.opened_at <= threshold
            )
        ).all()
        for evening in evenings:
            close_evening(evening)
        if evenings:
            session.commit()
        return len(evenings)


def recover_interrupted_songs(session: Session) -> int:
    """Au redémarrage, la chanson interrompue repasse en tête de file (section 12).

    Pas de reprise à la position exacte : juste un replacement en tête, rejoué
    depuis le début.
    """
    evenings = session.scalars(
        select(Evening).where(Evening.status == EveningStatus.OPEN)
    ).all()
    recovered = 0
    for evening in evenings:
        playing = session.scalars(
            select(QueueEntry).where(
                QueueEntry.evening_id == evening.id, QueueEntry.status == QueueStatus.PLAYING
            )
        ).all()
        # À l'envers : la première entrée interrompue finit en tête. `pin_first`
        # décale les autres épinglages, dont celui d'une chanson mise de côté
        # par « Attendre », plutôt que de créer deux entrées épinglées en 0.
        for entry in reversed(playing):
            entry.status = QueueStatus.WAITING
            entry.waiting_since = utcnow()
            pin_first(ordered_queue(session, evening), entry)
            recovered += 1
    if recovered:
        session.commit()
    return recovered


def estimate_queue_end(
    session: Session,
    evening: Evening,
    *,
    inter_song_wait_seconds: float,
    now: datetime | None = None,
) -> datetime:
    """Heure estimée de fin de la file, d'après la durée des chansons en attente

    et le temps d'attente réglé entre deux chansons (section 3).
    """
    now = now or utcnow()
    waiting_ids = [
        entry.track_id
        for entry in ordered_queue(session, evening)
        if entry.status == QueueStatus.WAITING
    ]
    if not waiting_ids:
        return now
    durations = {
        track.id: track.duration_seconds
        for track in session.scalars(select(Track).where(Track.id.in_(waiting_ids)))
    }
    total_seconds = sum(
        durations.get(track_id, 0.0) + inter_song_wait_seconds for track_id in waiting_ids
    )
    return now + timedelta(seconds=total_seconds)


def can_still_accept(evening: Evening, estimated_end: datetime) -> bool:
    """Si aucune heure de fin n'est réglée, aucune échéance ne bloque les ajouts."""
    if evening.end_time is None:
        return True
    return estimated_end <= evening.end_time


class NoSongToSwapError(Exception):
    """« Attendre » exige une chanson en cours et une chanson suivante."""


def current_entry(session: Session, evening: Evening) -> QueueEntry | None:
    return session.scalars(
        select(QueueEntry).where(
            QueueEntry.evening_id == evening.id, QueueEntry.status == QueueStatus.PLAYING
        )
    ).first()


def _start(session: Session, entry: QueueEntry) -> None:
    """Passe une entrée en lecture et la consigne dans la mémoire des soirées."""
    mark_playing(entry)
    record_play(session, entry)


async def _load_and_play(hub: PlaybackHub, entry: QueueEntry) -> None:
    await hub.apply_command(LoadCommand(track_id=entry.track_id), sender=None)
    await hub.apply_command(PlayCommand(), sender=None)


async def advance_evening(
    session: Session,
    evening: Evening,
    hub: PlaybackHub,
    *,
    respect_stop_flag: bool,
) -> QueueEntry | None:
    """Marque la chanson en cours comme chantée et charge la suivante.

    Le bouton « passage à la suivante » de la télécommande force toujours le
    passage (``respect_stop_flag=False``). Le déclenchement automatique à la
    fin naturelle d'une chanson (bloc E) respecte en revanche le drapeau
    d'arrêt différé posé par « arrêt à la fin de la chanson en cours »
    (section 8) : la chanson en cours reste ``playing``, rien n'est consommé
    dans la file, l'écran se met simplement en pause (« pause sur place »).
    """
    if respect_stop_flag and evening.stop_after_current:
        await hub.apply_command(PauseCommand(), sender=None)
        return None

    current = current_entry(session, evening)
    if current is not None:
        mark_done(current)

    next_entry = pick_next(session, evening)
    if next_entry is not None:
        _start(session, next_entry)
    evening.stop_after_current = False
    session.commit()

    if next_entry is not None:
        await _load_and_play(hub, next_entry)
    else:
        await hub.apply_command(StopCommand(), sender=None)
    return next_entry


async def wait_current(session: Session, evening: Evening, hub: PlaybackHub) -> QueueEntry:
    """« Attendre » (section 3) : la chanson en cours repasse en attente, épinglée

    juste après la suivante, qui démarre aussitôt. Sa reprise ultérieure ne
    sera pas comptée une seconde fois dans la mémoire des soirées.
    """
    current = current_entry(session, evening)
    next_entry = pick_next(session, evening)
    if current is None or next_entry is None:
        raise NoSongToSwapError()
    current.status = QueueStatus.WAITING
    _start(session, next_entry)
    # La suivante étant désormais en lecture, « juste après elle » est la tête de file.
    pin_first(ordered_queue(session, evening), current)
    session.commit()
    await _load_and_play(hub, next_entry)
    return next_entry
