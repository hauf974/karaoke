from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..db import get_session
from ..models import KeyValue

router = APIRouter(
    prefix="/admin/settings",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)

ProcessingLocation = Literal["server", "local"]
DEFAULT_PROCESSING_LOCATION: ProcessingLocation = "local"
DEFAULT_AUDIO_EFFECTS_ENABLED = False
# Un seul algorithme implémenté pour l'instant, mais réglable pour en tester
# d'autres plus tard, comme demandé en section 3.
QueueSortAlgorithm = Literal["equite_jamais_chante"]
DEFAULT_QUEUE_SORT_ALGORITHM: QueueSortAlgorithm = "equite_jamais_chante"
DEFAULT_QUEUE_LIMIT_PER_SINGER = 3
# Tri automatique à l'ajout (section 3) : désactivé, une nouvelle chanson est
# épinglée en fin de file au lieu de prendre sa place selon l'algorithme.
DEFAULT_QUEUE_AUTO_SORT_ON_ADD = True
# Sert aussi de décompte par défaut de l'écran d'attente entre deux chansons
# (section 7) : les deux notions se recouvrent, un seul réglage.
DEFAULT_INTER_SONG_WAIT_SECONDS = 5
# Bloc F : bandeau d'annonces et écran d'attente (section 7).
DEFAULT_BANNER_ENABLED = True
DEFAULT_ANNOUNCEMENT_DISPLAY_SECONDS = 10
DEFAULT_ANNOUNCEMENT_PAUSE_SECONDS = 20
DEFAULT_NEXT_SINGER_LEAD_SECONDS = 30
DEFAULT_WAITING_SCREEN_ENABLED = True
# Mode autonome (section 9), reporté depuis le jalon 4 : le QR code et
# l'interface client ne sont actifs que si ce réglage est activé.
DEFAULT_AUTONOMOUS_MODE = False
# Canal d'alerte (section 6.4, section 9) : un seul actif à la fois. Les
# paramètres propres à chaque canal (jetons, SMTP) viennent de l'environnement
# (backend/app/config.py), jamais de ce réglage.
AlertChannel = Literal["none", "email", "telegram"]
DEFAULT_ALERT_CHANNEL: AlertChannel = "none"


class SettingsRead(BaseModel):
    processing_location: ProcessingLocation
    audio_effects_enabled: bool
    queue_sort_algorithm: QueueSortAlgorithm
    queue_limit_per_singer: int
    queue_auto_sort_on_add: bool
    inter_song_wait_seconds: int
    banner_enabled: bool
    announcement_display_seconds: int
    announcement_pause_seconds: int
    next_singer_lead_seconds: int
    waiting_screen_enabled: bool
    autonomous_mode: bool
    alert_channel: AlertChannel


class SettingsUpdate(BaseModel):
    processing_location: ProcessingLocation | None = None
    audio_effects_enabled: bool | None = None
    queue_sort_algorithm: QueueSortAlgorithm | None = None
    queue_limit_per_singer: int | None = Field(default=None, ge=1)
    queue_auto_sort_on_add: bool | None = None
    inter_song_wait_seconds: int | None = Field(default=None, ge=0)
    banner_enabled: bool | None = None
    announcement_display_seconds: int | None = Field(default=None, ge=1)
    announcement_pause_seconds: int | None = Field(default=None, ge=0)
    next_singer_lead_seconds: int | None = Field(default=None, ge=0)
    waiting_screen_enabled: bool | None = None
    autonomous_mode: bool | None = None
    alert_channel: AlertChannel | None = None


def _read_bool(session: Session, key: str, default: bool) -> bool:
    row = session.get(KeyValue, key)
    return default if row is None else row.value == "true"


def _read_str(session: Session, key: str, default: str) -> str:
    row = session.get(KeyValue, key)
    return default if row is None else row.value


def _read_int(session: Session, key: str, default: int) -> int:
    row = session.get(KeyValue, key)
    return default if row is None else int(row.value)


def read_settings(session: Session) -> SettingsRead:
    row = session.get(KeyValue, "processing_location")
    value = row.value if row is not None else DEFAULT_PROCESSING_LOCATION
    return SettingsRead(
        processing_location=value,
        audio_effects_enabled=_read_bool(
            session, "audio_effects_enabled", DEFAULT_AUDIO_EFFECTS_ENABLED
        ),
        queue_sort_algorithm=_read_str(
            session, "queue_sort_algorithm", DEFAULT_QUEUE_SORT_ALGORITHM
        ),
        queue_limit_per_singer=_read_int(
            session, "queue_limit_per_singer", DEFAULT_QUEUE_LIMIT_PER_SINGER
        ),
        queue_auto_sort_on_add=_read_bool(
            session, "queue_auto_sort_on_add", DEFAULT_QUEUE_AUTO_SORT_ON_ADD
        ),
        inter_song_wait_seconds=_read_int(
            session, "inter_song_wait_seconds", DEFAULT_INTER_SONG_WAIT_SECONDS
        ),
        banner_enabled=_read_bool(session, "banner_enabled", DEFAULT_BANNER_ENABLED),
        announcement_display_seconds=_read_int(
            session, "announcement_display_seconds", DEFAULT_ANNOUNCEMENT_DISPLAY_SECONDS
        ),
        announcement_pause_seconds=_read_int(
            session, "announcement_pause_seconds", DEFAULT_ANNOUNCEMENT_PAUSE_SECONDS
        ),
        next_singer_lead_seconds=_read_int(
            session, "next_singer_lead_seconds", DEFAULT_NEXT_SINGER_LEAD_SECONDS
        ),
        waiting_screen_enabled=_read_bool(
            session, "waiting_screen_enabled", DEFAULT_WAITING_SCREEN_ENABLED
        ),
        autonomous_mode=_read_bool(session, "autonomous_mode", DEFAULT_AUTONOMOUS_MODE),
        alert_channel=_read_str(session, "alert_channel", DEFAULT_ALERT_CHANNEL),
    )


@router.get("", response_model=SettingsRead)
def get_settings_values(session: Session = Depends(get_session)) -> SettingsRead:
    return read_settings(session)


@router.put("", response_model=SettingsRead)
def update_settings_values(
    payload: SettingsUpdate, session: Session = Depends(get_session)
) -> SettingsRead:
    changed = False
    if payload.processing_location is not None:
        session.merge(KeyValue(key="processing_location", value=payload.processing_location))
        changed = True
    if payload.audio_effects_enabled is not None:
        session.merge(
            KeyValue(
                key="audio_effects_enabled",
                value="true" if payload.audio_effects_enabled else "false",
            )
        )
        changed = True
    if payload.queue_sort_algorithm is not None:
        session.merge(
            KeyValue(key="queue_sort_algorithm", value=payload.queue_sort_algorithm)
        )
        changed = True
    if payload.queue_limit_per_singer is not None:
        session.merge(
            KeyValue(
                key="queue_limit_per_singer", value=str(payload.queue_limit_per_singer)
            )
        )
        changed = True
    if payload.queue_auto_sort_on_add is not None:
        session.merge(
            KeyValue(
                key="queue_auto_sort_on_add",
                value="true" if payload.queue_auto_sort_on_add else "false",
            )
        )
        changed = True
    if payload.inter_song_wait_seconds is not None:
        session.merge(
            KeyValue(
                key="inter_song_wait_seconds", value=str(payload.inter_song_wait_seconds)
            )
        )
        changed = True
    if payload.banner_enabled is not None:
        session.merge(
            KeyValue(key="banner_enabled", value="true" if payload.banner_enabled else "false")
        )
        changed = True
    if payload.announcement_display_seconds is not None:
        session.merge(
            KeyValue(
                key="announcement_display_seconds",
                value=str(payload.announcement_display_seconds),
            )
        )
        changed = True
    if payload.announcement_pause_seconds is not None:
        session.merge(
            KeyValue(
                key="announcement_pause_seconds",
                value=str(payload.announcement_pause_seconds),
            )
        )
        changed = True
    if payload.next_singer_lead_seconds is not None:
        session.merge(
            KeyValue(
                key="next_singer_lead_seconds", value=str(payload.next_singer_lead_seconds)
            )
        )
        changed = True
    if payload.waiting_screen_enabled is not None:
        session.merge(
            KeyValue(
                key="waiting_screen_enabled",
                value="true" if payload.waiting_screen_enabled else "false",
            )
        )
        changed = True
    if payload.autonomous_mode is not None:
        session.merge(
            KeyValue(key="autonomous_mode", value="true" if payload.autonomous_mode else "false")
        )
        changed = True
    if payload.alert_channel is not None:
        session.merge(KeyValue(key="alert_channel", value=payload.alert_channel))
        changed = True
    if changed:
        session.commit()
    return read_settings(session)
