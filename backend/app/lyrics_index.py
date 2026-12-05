"""Index plein texte des paroles (section 5, « Élargir la recherche aux paroles »).

Table virtuelle SQLite FTS5 dont le `rowid` est l'identifiant de la piste. Le
texte indexé est celui des lignes de paroles, sans balise de minutage, passé
par `fold` comme la saisie : une seule fonction normalise les deux côtés.
"""

from pathlib import Path

from sqlalchemy import Connection, column, select, table, text
from sqlalchemy.orm import Session

from .history import play_counts
from .lyrics import parse_lrc
from .models import KeyValue, Track, TrackStatus
from .models.tracks import fold
from .search import rank_tracks

CREATE_LYRICS_INDEX = (
    "CREATE VIRTUAL TABLE IF NOT EXISTS lyrics_fts "
    "USING fts5(content, tokenize='unicode61 remove_diacritics 2')"
)
# À incrémenter quand le texte indexé change de forme (par exemple si `fold`
# évolue) : le démarrage suivant vide l'index et le reconstruit entièrement.
LYRICS_INDEX_VERSION = "2"
_LYRICS_INDEX_VERSION_KEY = "lyrics_index_version"
_LYRICS_FTS = table("lyrics_fts", column("rowid"))


def create_lyrics_index(connection: Connection) -> None:
    connection.execute(text(CREATE_LYRICS_INDEX))


def lyrics_plain_text(raw_lrc: str) -> str:
    """Texte indexé : lignes de paroles sans minutage, repliées par `fold`."""
    return fold(" ".join(line.text for line in parse_lrc(raw_lrc)))


def unindex_lyrics(session: Session, track_id: int) -> None:
    session.execute(text("DELETE FROM lyrics_fts WHERE rowid = :id"), {"id": track_id})


def index_lyrics(session: Session, track_id: int, raw_lrc: str) -> None:
    """Remplace le texte indexé d'une piste. À appeler dans la transaction qui

    modifie les paroles, pour que l'index ne diverge jamais de la base.
    """
    unindex_lyrics(session, track_id)
    content = lyrics_plain_text(raw_lrc)
    if content:
        session.execute(
            text("INSERT INTO lyrics_fts (rowid, content) VALUES (:id, :content)"),
            {"id": track_id, "content": content},
        )


def backfill_lyrics_index(session: Session, library_dir: Path) -> int:
    """Indexe au démarrage les pistes à paroles absentes de l'index (pistes

    antérieures au sprint 2, ou créées par le worker du serveur), après avoir
    vidé un index construit par une version antérieure. Idempotent.
    """
    version = session.get(KeyValue, _LYRICS_INDEX_VERSION_KEY)
    if version is None or version.value != LYRICS_INDEX_VERSION:
        session.execute(text("DELETE FROM lyrics_fts"))
        session.merge(KeyValue(key=_LYRICS_INDEX_VERSION_KEY, value=LYRICS_INDEX_VERSION))
    tracks = session.scalars(
        select(Track).where(
            Track.lyrics_path.is_not(None),
            Track.id.not_in(select(_LYRICS_FTS.c.rowid)),
        )
    ).all()
    indexed = 0
    for track in tracks:
        path = library_dir / track.lyrics_path
        if path.is_file():
            index_lyrics(session, track.id, path.read_text(encoding="utf-8"))
            indexed += 1
    session.commit()
    return indexed


def search_lyrics(
    session: Session,
    *,
    q: str,
    limit: int,
    exclude_statuses: tuple[TrackStatus, ...] = (),
) -> list[Track]:
    """Pistes dont les paroles contiennent chaque mot (en début de mot, pour

    tolérer une saisie incomplète), les plus chantées d'abord.
    """
    words = fold(q).split()
    if not words:
        return []
    match = " ".join(f'"{word}"*' for word in words)
    matching_ids = select(_LYRICS_FTS.c.rowid).where(
        text("lyrics_fts MATCH :match").bindparams(match=match)
    )
    query = select(Track).where(Track.id.in_(matching_ids))
    if exclude_statuses:
        query = query.where(Track.status.not_in(exclude_statuses))
    return rank_tracks(session.scalars(query), [], play_counts(session))[:limit]
