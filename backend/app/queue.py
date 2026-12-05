from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Evening, EveningStatus, QueueEntry, QueueStatus, Singer
from .models.base import utcnow

DEFAULT_QUEUE_LIMIT_PER_SINGER = 3

# Statuts qui comptent encore comme « la chanson occupe une place » : refusés pour
# les doublons (section 5), et pour la limite par chanteur (section 3) hors la
# chanson en train de jouer, qui n'est plus « en attente ».
_OCCUPIES_A_SLOT = (
    QueueStatus.WAITING,
    QueueStatus.ON_HOLD,
    QueueStatus.PLAYING,
    QueueStatus.DONE,
)
_COUNTS_TOWARD_LIMIT = (QueueStatus.WAITING, QueueStatus.ON_HOLD)
_VISIBLE_IN_QUEUE = (QueueStatus.WAITING, QueueStatus.ON_HOLD)


class DuplicateTrackError(Exception):
    """Le titre est déjà chanté ou déjà en attente dans cette soirée."""


class QueueLimitError(Exception):
    """Le chanteur a déjà atteint sa limite de chansons en attente."""


class QueueChangedError(Exception):
    """La file a changé depuis l'affichage sur lequel porte la demande."""


def get_open_evening(session: Session) -> Evening | None:
    return session.scalars(
        select(Evening).where(Evening.status == EveningStatus.OPEN)
    ).one_or_none()


def get_or_create_singer(session: Session, evening: Evening, name: str) -> Singer:
    """Chanteur créé par l'animateur (section 2), sans identifiant d'appareil.

    Le mode autonome (section 4) permet à deux clients de partager le même
    prénom : plusieurs lignes `Singer` peuvent donc porter le même nom dans la
    même soirée. Seul un chanteur déjà créé par l'animateur (`device_id` nul)
    est réutilisé, jamais celui d'un client, pour ne pas mélanger leurs
    rotations respectives ; `.first()` plutôt que `.one_or_none()` pour rester
    déterministe même si l'invariant venait à être violé.
    """
    name = name.strip()
    existing = session.scalars(
        select(Singer)
        .where(
            Singer.evening_id == evening.id,
            Singer.name == name,
            Singer.device_id.is_(None),
        )
        .order_by(Singer.id)
    ).first()
    if existing is not None:
        return existing
    singer = Singer(evening_id=evening.id, name=name)
    session.add(singer)
    session.flush()
    return singer


def find_singer_by_device(session: Session, evening: Evening, device_id: str) -> Singer | None:
    return session.scalars(
        select(Singer).where(Singer.evening_id == evening.id, Singer.device_id == device_id)
    ).one_or_none()


def register_client_singer(
    session: Session, evening: Evening, *, device_id: str, name: str
) -> Singer:
    """Inscription d'un client en mode autonome (section 4).

    L'identité de rotation est l'appareil, pas le prénom saisi : un appareil déjà
    connu dans cette soirée est retrouvé et simplement renommé si besoin, jamais
    dupliqué. Une nouvelle soirée (code de session différent) ne retrouve aucune
    ligne et déclenche une nouvelle inscription, par construction.
    """
    existing = find_singer_by_device(session, evening, device_id)
    if existing is not None:
        existing.name = name.strip()
        return existing
    singer = Singer(evening_id=evening.id, name=name.strip(), device_id=device_id)
    session.add(singer)
    session.flush()
    return singer


def songs_sung_counts(session: Session, evening: Evening) -> dict[int, int]:
    rows = session.execute(
        select(QueueEntry.singer_id, func.count())
        .where(QueueEntry.evening_id == evening.id, QueueEntry.status == QueueStatus.DONE)
        .group_by(QueueEntry.singer_id)
    ).all()
    return {singer_id: count for singer_id, count in rows}


def build_order(entries: list[QueueEntry], song_counts: dict[int, int]) -> list[QueueEntry]:
    """Ordonne les entrées visibles de la file.

    Priorité absolue aux chanteurs n'ayant jamais chanté (compteur à zéro), puis
    rotation équitable par nombre de chansons chantées puis ancienneté d'attente
    (section 3). Les entrées épinglées manuellement ne sont jamais réévaluées :
    elles sont réinsérées à leur position exacte dans le résultat trié des
    autres entrées (section 3, déplacement manuel).
    """
    pinned = sorted(
        (entry for entry in entries if entry.manual_position is not None),
        key=lambda entry: entry.manual_position,
    )
    floating = sorted(
        (entry for entry in entries if entry.manual_position is None),
        key=lambda entry: (song_counts.get(entry.singer_id, 0), entry.waiting_since),
    )
    result = list(floating)
    for entry in pinned:
        index = min(max(entry.manual_position, 0), len(result))
        result.insert(index, entry)
    return result


def ordered_queue(session: Session, evening: Evening) -> list[QueueEntry]:
    entries = session.scalars(
        select(QueueEntry).where(
            QueueEntry.evening_id == evening.id,
            QueueEntry.status.in_(_VISIBLE_IN_QUEUE),
        )
    ).all()
    return build_order(list(entries), songs_sung_counts(session, evening))


def pick_next(session: Session, evening: Evening) -> QueueEntry | None:
    for entry in ordered_queue(session, evening):
        if entry.status == QueueStatus.WAITING:
            return entry
    return None


def _waiting_count(session: Session, evening: Evening, singer: Singer) -> int:
    return session.scalar(
        select(func.count()).where(
            QueueEntry.evening_id == evening.id,
            QueueEntry.singer_id == singer.id,
            QueueEntry.status.in_(_COUNTS_TOWARD_LIMIT),
        )
    )


def add_to_queue(
    session: Session,
    evening: Evening,
    *,
    track_id: int,
    singer: Singer,
    limit: int = DEFAULT_QUEUE_LIMIT_PER_SINGER,
    auto_sort: bool = True,
) -> QueueEntry:
    """`auto_sort` reflète le réglage `queue_auto_sort_on_add` : à faux, la

    nouvelle entrée est épinglée en fin de file (section 3).
    """
    duplicate = session.scalars(
        select(QueueEntry).where(
            QueueEntry.evening_id == evening.id,
            QueueEntry.track_id == track_id,
            QueueEntry.status.in_(_OCCUPIES_A_SLOT),
        )
    ).first()
    if duplicate is not None:
        raise DuplicateTrackError()

    if _waiting_count(session, evening, singer) >= limit:
        raise QueueLimitError()

    now = utcnow()
    entry = QueueEntry(
        evening_id=evening.id,
        track_id=track_id,
        singer_id=singer.id,
        requested_at=now,
        waiting_since=now,
        manual_position=None if auto_sort else end_position(ordered_queue(session, evening)),
    )
    session.add(entry)
    session.flush()
    return entry


def change_singer(
    session: Session,
    evening: Evening,
    entry: QueueEntry,
    singer: Singer,
    *,
    limit: int = DEFAULT_QUEUE_LIMIT_PER_SINGER,
) -> None:
    """Attribue l'entrée à un autre chanteur de la soirée (section 8).

    La limite par chanteur s'applique comme à l'ajout, sauf si l'entrée ne
    compte pas dans la limite (chanson en cours) ou ne change pas de chanteur.
    L'ancienneté d'attente est conservée ; une entrée non épinglée reprend la
    place que l'algorithme de tri donne à son nouveau chanteur.
    """
    if entry.singer_id == singer.id:
        return
    counts = entry.status in _COUNTS_TOWARD_LIMIT
    if counts and _waiting_count(session, evening, singer) >= limit:
        raise QueueLimitError()
    entry.singer_id = singer.id


def hold(entry: QueueEntry) -> None:
    entry.status = QueueStatus.ON_HOLD


def resume(entry: QueueEntry) -> None:
    """Reprise d'une entrée en attente spéciale : repart dans la rotation comme

    si elle rejoignait la file à cet instant (section 8).
    """
    entry.status = QueueStatus.WAITING
    entry.waiting_since = utcnow()


def postpone(entry: QueueEntry) -> None:
    """Chanteur absent à son tour : repart plus loin dans la rotation, sans

    pénalité de nombre de chansons (section 3).
    """
    entry.waiting_since = utcnow()


def remove(entry: QueueEntry) -> None:
    entry.status = QueueStatus.REMOVED


def pin(entry: QueueEntry, position: int) -> None:
    entry.manual_position = max(position, 0)


def end_position(entries: list[QueueEntry]) -> int:
    """Position d'épinglage en fin de file : après toutes les entrées, et après

    le plus grand épinglage existant pour que deux ajouts successifs restent
    dans leur ordre même si la file a raccourci entre-temps.
    """
    pins = [entry.manual_position + 1 for entry in entries if entry.manual_position is not None]
    return max([len(entries), *pins])


def pin_first(entries: list[QueueEntry], entry: QueueEntry) -> None:
    """Épingle `entry` en tête de file (« Attendre », section 3). Les autres

    épinglages reculent d'un rang, comme les entrées qu'ils côtoient : ils
    gardent leur place relative et aucun n'est à égalité avec la tête.
    """
    for other in entries:
        if other.manual_position is not None:
            other.manual_position += 1
    entry.manual_position = 0


Pins = list[tuple[int, int]]


def apply_order(
    entries: list[QueueEntry],
    expected_ids: list[int],
    pins: Pins,
    song_counts: dict[int, int],
) -> list[QueueEntry]:
    """Réordonnancement manuel de la file (glisser-déposer, section 3).

    `entries` est la file actuelle, dans son ordre ; `expected_ids` celle que
    voyait l'animateur au moment du dépôt. Si elles diffèrent (chanson passée
    en lecture, « Attendre », ajout ou retrait depuis un autre appareil), les
    rangs demandés ne veulent plus rien dire : `QueueChangedError`, rien
    n'est modifié. Sinon, pose les épinglages demandés, puis renormalise :
    chaque entrée épinglée est réépinglée à son rang dans l'ordre obtenu.
    Sans cette étape, un épinglage périmé (rang devenu trop grand après des
    chansons passées, ou décalé par `pin_first` et `end_position`) ne
    correspondrait plus au rang affiché. Les entrées non épinglées le restent.
    """
    if [entry.id for entry in entries] != expected_ids:
        raise QueueChangedError()
    by_id = {entry.id: entry for entry in entries}
    for entry_id, position in pins:
        pin(by_id[entry_id], position)
    order = build_order(entries, song_counts)
    for index, entry in enumerate(order):
        if entry.manual_position is not None:
            entry.manual_position = index
    return order


def unpin_all(entries: list[QueueEntry]) -> Pins:
    """« Trier automatiquement » (section 3) : retire tous les épinglages et

    renvoie les couples (entrée, position) retirés, de quoi annuler.
    """
    previous = [
        (entry.id, entry.manual_position)
        for entry in entries
        if entry.manual_position is not None
    ]
    for entry in entries:
        entry.manual_position = None
    return previous


def restore_pins(entries: list[QueueEntry], pins: Pins) -> None:
    """Annule un tri automatique : rétablit les épinglages donnés sur les

    entrées restées non épinglées. Un épinglage posé après le tri (« Attendre »,
    ajout en fin de file, déplacement) n'est pas touché ; les entrées inconnues
    de `entries` (sorties de la file, ou d'une autre soirée) sont ignorées.
    """
    by_id = {entry.id: entry for entry in entries}
    for entry_id, position in pins:
        entry = by_id.get(entry_id)
        if entry is not None and entry.manual_position is None:
            pin(entry, position)


def mark_playing(entry: QueueEntry) -> None:
    entry.status = QueueStatus.PLAYING
    entry.played_at = utcnow()


def mark_done(entry: QueueEntry) -> None:
    entry.status = QueueStatus.DONE
    entry.done_at = utcnow()
