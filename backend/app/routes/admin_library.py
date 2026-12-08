from datetime import datetime

import shutil
import tempfile
from pathlib import Path

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..bundle import BundleError, BundleMetadata, check_audio, extract_bundle
from ..config import Settings, get_settings
from ..db import get_session
from ..lyrics import parse_lrc
from ..lyrics_index import index_lyrics, unindex_lyrics
from ..models import (
    ImportJob,
    ImportStatus,
    QueueEntry,
    QueueStatus,
    Track,
    TrackSource,
    TrackStatus,
)
from ..models.tracks import fold
from ..queue import get_open_evening
from ..slug import slugify
from .library import _resolve_library_file

router = APIRouter(
    prefix="/admin/library",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


# Minutage au mot facultatif, rangé à côté de lyrics.lrc (sprint 5).
WORDS_FILE = "words.json"


class TrackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    artist: str
    title: str
    duration_seconds: float
    vocal_path: str
    instrumental_path: str
    lyrics_path: str | None
    status: TrackStatus
    source: TrackSource
    created_at: datetime


@router.get("", response_model=list[TrackRead])
def list_tracks(session: Session = Depends(get_session)) -> list[Track]:
    query = select(Track).order_by(Track.artist, Track.title, Track.id)
    return list(session.scalars(query))


def _extract_and_validate_bundle(
    bundle: UploadFile, settings: Settings
) -> tuple[Path, BundleMetadata, bool, float]:
    """Extrait et valide un bundle dans un dossier temporaire sous la bibliothèque.

    Partagé par la création (`upload_bundle`) et le remplacement d'une version
    ratée (`replace_track`) : seul le placement final des fichiers diffère.
    Renvoie le dossier de contenu, les métadonnées, la présence de paroles et la
    durée mesurée. L'appelant doit déplacer ou nettoyer le dossier renvoyé.
    """
    library = settings.library_dir
    library.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".upload-", dir=library))
    content = staging / "content"
    try:
        metadata, has_lyrics = extract_bundle(bundle.file, content)
        duration = check_audio(content, metadata)
    except BundleError as error:
        shutil.rmtree(staging, ignore_errors=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    (content / "metadata.json").unlink()
    return content, metadata, has_lyrics, duration


@router.post("/upload", response_model=TrackRead, status_code=status.HTTP_201_CREATED)
def upload_bundle(
    bundle: UploadFile,
    job_id: Annotated[int | None, Form()] = None,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Track:
    if job_id is not None and session.get(ImportJob, job_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Demande introuvable")
    content, metadata, has_lyrics, duration = _extract_and_validate_bundle(bundle, settings)
    staging = content.parent
    final_directory: Path | None = None
    try:
        relative = Path(slugify(metadata.artist)) / slugify(metadata.title)
        final_directory = settings.library_dir / relative
        if final_directory.exists():
            raise HTTPException(
                status.HTTP_409_CONFLICT, detail="Ce titre existe déjà dans la bibliothèque"
            )
        final_directory.parent.mkdir(parents=True, exist_ok=True)
        content.rename(final_directory)

        track = Track(
            artist=metadata.artist,
            title=metadata.title,
            duration_seconds=duration,
            vocal_path=str(relative / "vocal.opus"),
            instrumental_path=str(relative / "instrumental.opus"),
            lyrics_path=str(relative / "lyrics.lrc") if has_lyrics else None,
            status=TrackStatus.READY if has_lyrics else TrackStatus.LYRICS_MISSING,
            source=TrackSource.LOCAL_BUNDLE,
        )
        session.add(track)
        try:
            session.flush()
            if has_lyrics:
                index_lyrics(
                    session, track.id, (final_directory / "lyrics.lrc").read_text(encoding="utf-8")
                )
            if job_id is not None:
                job = session.get(ImportJob, job_id)
                job.track_id = track.id
                job.status = ImportStatus.DONE if has_lyrics else ImportStatus.LYRICS_MISSING
                job.error_message = None
                job.assigned_agent_id = None
                job.locked_until = None
            session.commit()
        except Exception:
            session.rollback()
            shutil.rmtree(final_directory, ignore_errors=True)
            raise
        return track
    finally:
        shutil.rmtree(staging, ignore_errors=True)


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]

# Statuts qui occupent encore une place dans la soirée en cours (section 3) :
# supprimer une piste qui y figure romprait la file en direct.
_ACTIVE_IN_EVENING = (QueueStatus.WAITING, QueueStatus.ON_HOLD, QueueStatus.PLAYING)


class TrackUpdate(BaseModel):
    artist: Name | None = None
    title: Name | None = None
    status: TrackStatus | None = None


@router.put("/tracks/{track_id}", response_model=TrackRead)
def update_track(
    track_id: int, payload: TrackUpdate, session: Session = Depends(get_session)
) -> Track:
    """Correction de métadonnées (section 9) : ne renomme jamais le dossier sur

    disque, qui est un identifiant interne jamais exposé.
    """
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if payload.artist is not None:
        track.artist = payload.artist
    if payload.title is not None:
        track.title = payload.title
    if payload.status is not None:
        track.status = payload.status
    session.commit()
    return track


@router.delete("/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_track(
    track_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> None:
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    evening = get_open_evening(session)
    if evening is not None:
        active = session.scalars(
            select(QueueEntry).where(
                QueueEntry.evening_id == evening.id,
                QueueEntry.track_id == track.id,
                QueueEntry.status.in_(_ACTIVE_IN_EVENING),
            )
        ).first()
        if active is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail="Cette piste est dans la file de la soirée en cours",
            )
    directory = _resolve_library_file(settings, track.vocal_path).parent
    # Les entrées de file (soirées passées, ou déjà chantées/retirées dans la
    # soirée en cours) référencent la piste par une clé étrangère non nulle :
    # pas de conservation entre soirées (section 11), elles disparaissent avec
    # la piste plutôt que de bloquer la suppression.
    session.execute(delete(QueueEntry).where(QueueEntry.track_id == track.id))
    unindex_lyrics(session, track.id)
    session.delete(track)
    session.commit()
    shutil.rmtree(directory, ignore_errors=True)


@router.post("/tracks/{track_id}/replace", response_model=TrackRead)
def replace_track(
    track_id: int,
    bundle: UploadFile,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Track:
    """Remplacement d'une version ratée (section 9) : conserve l'identifiant de

    piste existant (jamais de suppression puis recréation), pour ne jamais
    casser une référence de file en cours. N'efface des paroles déjà présentes
    que si le nouveau bundle en apporte de nouvelles.
    """
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    content, metadata, has_lyrics, duration = _extract_and_validate_bundle(bundle, settings)
    staging = content.parent
    try:
        if fold(metadata.artist) != fold(track.artist) or fold(metadata.title) != fold(
            track.title
        ):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Le bundle ne correspond pas à cette piste (artiste ou titre différent)",
            )
        target_dir = _resolve_library_file(settings, track.vocal_path).parent
        relative_dir = Path(track.vocal_path).parent
        for name in ("vocal.opus", "instrumental.opus"):
            destination = target_dir / name
            destination.unlink(missing_ok=True)
            shutil.move(str(content / name), str(destination))
        if has_lyrics:
            lyrics_destination = target_dir / "lyrics.lrc"
            lyrics_destination.unlink(missing_ok=True)
            shutil.move(str(content / "lyrics.lrc"), str(lyrics_destination))
            # Le minutage au mot suit toujours le .lrc qu'il décrit : celui d'avant
            # est retiré même si le nouveau bundle n'en apporte pas.
            words_destination = target_dir / WORDS_FILE
            words_destination.unlink(missing_ok=True)
            if (content / WORDS_FILE).exists():
                shutil.move(str(content / WORDS_FILE), str(words_destination))
            track.lyrics_path = str(relative_dir / "lyrics.lrc")
            index_lyrics(session, track.id, lyrics_destination.read_text(encoding="utf-8"))
        track.duration_seconds = duration
        track.source = TrackSource.LOCAL_BUNDLE
        track.status = (
            TrackStatus.READY if track.lyrics_path is not None else TrackStatus.LYRICS_MISSING
        )
        session.commit()
        return track
    finally:
        shutil.rmtree(staging, ignore_errors=True)


class LyricsContentRead(BaseModel):
    content: str


class LyricsContentUpdate(BaseModel):
    content: str


@router.get("/tracks/{track_id}/lyrics", response_model=LyricsContentRead)
def get_lyrics_content(
    track_id: int,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> LyricsContentRead:
    """Texte brut du fichier `.lrc`, pour l'édition manuelle (section 9).

    Distinct de `GET /api/library/tracks/{id}/lyrics` (jalon 3), qui renvoie
    des lignes déjà analysées pour l'écran, pas le texte original.
    """
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if track.lyrics_path is None:
        return LyricsContentRead(content="")
    path = _resolve_library_file(settings, track.lyrics_path)
    if not path.is_file():
        return LyricsContentRead(content="")
    return LyricsContentRead(content=path.read_text(encoding="utf-8"))


@router.put("/tracks/{track_id}/lyrics", response_model=TrackRead)
def update_lyrics_content(
    track_id: int,
    payload: LyricsContentUpdate,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> Track:
    """Édition manuelle des paroles en LRC brut (section 9), validée au format

    avant écriture. Ne touche pas au statut `to_check` (signalé pour une autre
    raison) : seul `lyrics_missing` repasse en `ready`.
    """
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if not parse_lrc(payload.content):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Aucune ligne de paroles horodatée reconnue dans ce texte",
        )
    relative = track.lyrics_path or str(Path(track.vocal_path).parent / "lyrics.lrc")
    path = _resolve_library_file(settings, relative)
    path.write_text(payload.content, encoding="utf-8")
    track.lyrics_path = relative
    index_lyrics(session, track.id, payload.content)
    if track.status == TrackStatus.LYRICS_MISSING:
        track.status = TrackStatus.READY
    session.commit()
    return track
