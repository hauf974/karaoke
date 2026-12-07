from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..auth import require_any_role
from ..config import Settings, get_settings
from ..db import get_session
from ..history import most_played, play_counts
from ..lyrics import WORDS_FILE_NAME, load_word_timings, parse_lrc
from ..lyrics_index import search_lyrics
from ..models import Track, TrackStatus
from ..models.tracks import fold
from ..search import rank_tracks

router = APIRouter(
    prefix="/library",
    tags=["library"],
    dependencies=[Depends(require_any_role)],
)


class TrackSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    artist: str
    title: str
    duration_seconds: float
    status: TrackStatus
    has_lyrics: bool

    @classmethod
    def from_track(cls, track: Track) -> "TrackSummary":
        return cls(
            id=track.id,
            artist=track.artist,
            title=track.title,
            duration_seconds=track.duration_seconds,
            status=track.status,
            has_lyrics=track.lyrics_path is not None,
        )


def search_library(
    session: Session,
    *,
    q: str,
    limit: int,
    exclude_statuses: tuple[TrackStatus, ...] = (),
) -> list[Track]:
    """Recherche classée sur artiste et titre, partagée par la télécommande et

    l'interface client (section 5). Le filtrage se fait en SQL, le classement en
    Python (`rank_tracks`, par débuts de mot) : quelques milliers de titres au
    plus. `fold` ne laisse que lettres, chiffres et espaces : aucun joker `LIKE`
    ne peut passer. `exclude_statuses` sert au client : une piste signalée
    défectueuse (`to_check`) ne doit pas lui être proposée.
    """
    query = select(Track)
    if exclude_statuses:
        query = query.where(Track.status.not_in(exclude_statuses))
    terms = fold(q).split()
    for term in terms:
        query = query.where(
            or_(Track.artist_folded.contains(term), Track.title_folded.contains(term))
        )
    return rank_tracks(session.scalars(query), terms, play_counts(session))[:limit]


@router.get("/tracks", response_model=list[TrackSummary])
def search_tracks(
    q: str = Query(""),
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[TrackSummary]:
    tracks = search_library(session, q=q, limit=limit)
    return [TrackSummary.from_track(track) for track in tracks]


@router.get("/lyrics-search", response_model=list[TrackSummary])
def get_lyrics_search(
    q: str = Query(""),
    limit: int = Query(20, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[TrackSummary]:
    """« Élargir la recherche aux paroles » (section 5), jamais lancée automatiquement."""
    tracks = search_lyrics(session, q=q, limit=limit)
    return [TrackSummary.from_track(track) for track in tracks]


@router.get("/most-played", response_model=list[TrackSummary])
def get_most_played(
    limit: int = Query(20, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[TrackSummary]:
    """« Les plus chantées » (section 11), affiché quand le champ de recherche est vide."""
    return [TrackSummary.from_track(track) for track in most_played(session, limit=limit)]


@router.get("/tracks/{track_id}", response_model=TrackSummary)
def get_track(track_id: int, session: Session = Depends(get_session)) -> TrackSummary:
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return TrackSummary.from_track(track)


def _resolve_library_file(settings: Settings, relative: str) -> Path:
    """Résout un chemin relatif à `library_dir`, en refusant toute sortie du dossier."""
    library_dir = settings.library_dir.resolve()
    path = (settings.library_dir / relative).resolve()
    if not path.is_relative_to(library_dir):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return path


@router.get("/tracks/{track_id}/audio/{kind}")
def get_track_audio(
    track_id: int,
    kind: Literal["vocal", "instrumental"],
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    relative = track.vocal_path if kind == "vocal" else track.instrumental_path
    path = _resolve_library_file(settings, relative)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    # `FileResponse` gère lui-même les requêtes `Range` (nécessaire au déplacement
    # dans la chanson) : ne jamais le remplacer par une lecture d'octets maison.
    return FileResponse(path, media_type="audio/ogg; codecs=opus")


class LyricsWordRead(BaseModel):
    text: str
    start: float
    end: float


class LyricsLineRead(BaseModel):
    time: float
    text: str
    # Minutage au mot (début et fin de chaque mot, en secondes), seulement si
    # un `words.json` valable accompagne le `lyrics.lrc` ; sinon `None` et
    # l'écran remplit la ligne à l'estime.
    words: list[LyricsWordRead] | None = None


class LyricsRead(BaseModel):
    lines: list[LyricsLineRead]
    offset_ms: int


@router.get("/tracks/{track_id}/lyrics", response_model=LyricsRead)
def get_track_lyrics(
    track_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> LyricsRead:
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if track.lyrics_path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Cette piste n'a pas de paroles synchronisées")
    path = _resolve_library_file(settings, track.lyrics_path)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Le fichier de paroles a disparu du disque")
    raw = path.read_text(encoding="utf-8")
    lines = parse_lrc(raw)
    words = load_word_timings(raw, path.with_name(WORDS_FILE_NAME), lines) or [None] * len(lines)
    return LyricsRead(
        lines=[
            LyricsLineRead(
                time=line.time,
                text=line.text,
                words=None
                if line_words is None
                else [LyricsWordRead(text=w.text, start=w.start, end=w.end) for w in line_words],
            )
            for line, line_words in zip(lines, words)
        ],
        offset_ms=track.lyrics_offset_ms,
    )


class LyricsOffsetUpdate(BaseModel):
    offset_ms: int = Field(ge=-10_000, le=10_000)


@router.put("/tracks/{track_id}/lyrics-offset", response_model=TrackSummary)
def update_lyrics_offset(
    track_id: int,
    payload: LyricsOffsetUpdate,
    session: Session = Depends(get_session),
) -> TrackSummary:
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    track.lyrics_offset_ms = payload.offset_ms
    session.commit()
    return TrackSummary.from_track(track)
