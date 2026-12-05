"""Demandes d'ajout saisies par artiste et titre (section 5), partagées par le
client du mode autonome et la télécommande de l'animateur."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ImportChannel, ImportJob, ImportStatus, Track
from .models.tracks import fold

# Demandes encore à traiter : une nouvelle demande identique y est fusionnée.
OPEN_REQUEST_STATUSES = (ImportStatus.PENDING, ImportStatus.RUNNING)


class TrackAlreadyInLibrary(Exception):
    def __init__(self, track_id: int) -> None:
        super().__init__(track_id)
        self.track_id = track_id


def find_duplicate_request(session: Session, *, artist: str, title: str) -> ImportJob | None:
    """Fusion des demandes en doublon (section 5) : évite de traiter deux fois

    le même artiste et titre, comparés sans accent ni casse.
    """
    target_artist = fold(artist)
    target_title = fold(title)
    candidates = session.scalars(
        select(ImportJob).where(ImportJob.status.in_(OPEN_REQUEST_STATUSES))
    )
    for job in candidates:
        if job.artist and job.title and fold(job.artist) == target_artist and fold(job.title) == target_title:
            return job
    return None


def create_song_request(
    session: Session,
    *,
    artist: str,
    title: str,
    channel: ImportChannel,
    device_id: str | None = None,
) -> ImportJob:
    """Crée la demande, ou renvoie la demande identique déjà en cours.

    Lève `TrackAlreadyInLibrary` si le titre est déjà en bibliothèque : pas
    d'import inutile, la version existante est proposée (section 5). Ne valide
    pas la transaction : c'est à l'appelant de le faire.
    """
    existing_track = session.scalars(
        select(Track).where(
            Track.artist_folded == fold(artist),
            Track.title_folded == fold(title),
        )
    ).first()
    if existing_track is not None:
        raise TrackAlreadyInLibrary(existing_track.id)
    duplicate = find_duplicate_request(session, artist=artist, title=title)
    if duplicate is not None:
        return duplicate
    job = ImportJob(
        artist=artist,
        title=title,
        status=ImportStatus.PENDING,
        channel=channel,
        requested_by_device_id=device_id,
    )
    session.add(job)
    return job
