from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..db import get_session
from ..models import Announcement

router = APIRouter(
    prefix="/admin/announcements",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)

# Environ 120 caractères maximum (section 7 du cahier des charges), avec une
# marge pour ne pas rejeter une annonce à une poignée de caractères du seuil.
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class AnnouncementCreate(BaseModel):
    text: Text
    active: bool = True
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class AnnouncementUpdate(BaseModel):
    text: Text | None = None
    active: bool | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class AnnouncementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    active: bool
    starts_at: datetime | None
    ends_at: datetime | None
    created_at: datetime


def _get(session: Session, announcement_id: int) -> Announcement:
    announcement = session.get(Announcement, announcement_id)
    if announcement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Annonce inconnue")
    return announcement


@router.get("", response_model=list[AnnouncementRead])
def list_announcements(session: Session = Depends(get_session)) -> list[Announcement]:
    query = select(Announcement).order_by(Announcement.created_at.desc())
    return list(session.scalars(query))


@router.post("", response_model=AnnouncementRead, status_code=status.HTTP_201_CREATED)
def create_announcement(
    payload: AnnouncementCreate, session: Session = Depends(get_session)
) -> Announcement:
    announcement = Announcement(
        text=payload.text,
        active=payload.active,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
    )
    session.add(announcement)
    session.commit()
    return announcement


@router.put("/{announcement_id}", response_model=AnnouncementRead)
def update_announcement(
    announcement_id: int,
    payload: AnnouncementUpdate,
    session: Session = Depends(get_session),
) -> Announcement:
    announcement = _get(session, announcement_id)
    fields = payload.model_fields_set
    if payload.text is not None:
        announcement.text = payload.text
    if payload.active is not None:
        announcement.active = payload.active
    # `starts_at`/`ends_at` acceptent explicitement `null` pour effacer une
    # planification : seul un champ absent du corps de la requête est ignoré.
    if "starts_at" in fields:
        announcement.starts_at = payload.starts_at
    if "ends_at" in fields:
        announcement.ends_at = payload.ends_at
    session.commit()
    return announcement


@router.delete("/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_announcement(
    announcement_id: int, session: Session = Depends(get_session)
) -> None:
    announcement = _get(session, announcement_id)
    session.delete(announcement)
    session.commit()
