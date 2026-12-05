from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from .models import QueueEntry, Singer, SongPlay, Track


def record_play(session: Session, entry: QueueEntry) -> None:
    """Consigne le lancement d'une entrée de file dans la mémoire des soirées.

    Idempotent : une entrée déjà consignée (relancée après « Attendre » ou un
    redémarrage du serveur) est ignorée sans erreur grâce à l'unicité de
    `queue_entry_id`.
    """
    track = session.get(Track, entry.track_id)
    singer = session.get(Singer, entry.singer_id)
    session.execute(
        insert(SongPlay)
        .values(
            evening_id=entry.evening_id,
            queue_entry_id=entry.id,
            track_id=entry.track_id,
            artist=track.artist,
            title=track.title,
            singer_name=singer.name,
            played_at=entry.played_at,
        )
        .on_conflict_do_nothing(index_elements=[SongPlay.queue_entry_id])
    )


def play_counts(session: Session) -> dict[int, int]:
    """Nombre de passages par piste, dérivé de l'historique (aucun compteur stocké)."""
    rows = session.execute(
        select(SongPlay.track_id, func.count())
        .where(SongPlay.track_id.is_not(None))
        .group_by(SongPlay.track_id)
    ).all()
    return {track_id: count for track_id, count in rows}

