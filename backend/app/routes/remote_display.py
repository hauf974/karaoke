from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..auth import require_remote
from ..db import get_session
from ..models import Announcement
from ..models.base import utcnow
from .admin_settings import SettingsRead, read_settings

router = APIRouter(
    prefix="/remote",
    tags=["remote"],
    dependencies=[Depends(require_remote)],
)


class DisplaySettingsRead(BaseModel):
    inter_song_wait_seconds: int
    banner_enabled: bool
    announcement_display_seconds: int
    announcement_pause_seconds: int
    next_singer_lead_seconds: int
    waiting_screen_enabled: bool


def _display_settings(settings: SettingsRead) -> DisplaySettingsRead:
    return DisplaySettingsRead(
        inter_song_wait_seconds=settings.inter_song_wait_seconds,
        banner_enabled=settings.banner_enabled,
        announcement_display_seconds=settings.announcement_display_seconds,
        announcement_pause_seconds=settings.announcement_pause_seconds,
        next_singer_lead_seconds=settings.next_singer_lead_seconds,
        waiting_screen_enabled=settings.waiting_screen_enabled,
    )


@router.get("/display-settings", response_model=DisplaySettingsRead)
def get_display_settings(session: Session = Depends(get_session)) -> DisplaySettingsRead:
    """Le strict nécessaire à l'écran, qui n'a que le rôle `remote` (section 10)."""
    return _display_settings(read_settings(session))


class AnnouncementPublicRead(BaseModel):
    id: int
    text: str


@router.get("/announcements", response_model=list[AnnouncementPublicRead])
def get_active_announcements(
    session: Session = Depends(get_session),
) -> list[AnnouncementPublicRead]:
    """Annonces actives et dans leur fenêtre temporelle, à l'instant présent."""
    now = utcnow()
    query = select(Announcement).where(
        Announcement.active.is_(True),
        or_(Announcement.starts_at.is_(None), Announcement.starts_at <= now),
        or_(Announcement.ends_at.is_(None), Announcement.ends_at >= now),
    )
    return [
        AnnouncementPublicRead(id=row.id, text=row.text)
        for row in session.scalars(query)
    ]
