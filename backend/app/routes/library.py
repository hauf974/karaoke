from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ..auth import require_any_role
from ..db import get_session
from ..models import Track, TrackStatus
from ..models.tracks import fold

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


@router.get("/tracks", response_model=list[TrackSummary])
def search_tracks(
    q: str = Query(""),
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
) -> list[TrackSummary]:
    query = select(Track).order_by(Track.artist, Track.title, Track.id).limit(limit)
    terms = fold(q).split()
    if terms:
        query = query.where(
            and_(
                *(
                    or_(Track.artist_folded.contains(term), Track.title_folded.contains(term))
                    for term in terms
                )
            )
        )
    tracks = session.scalars(query)
    return [TrackSummary.from_track(track) for track in tracks]


@router.get("/tracks/{track_id}", response_model=TrackSummary)
def get_track(track_id: int, session: Session = Depends(get_session)) -> TrackSummary:
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return TrackSummary.from_track(track)
