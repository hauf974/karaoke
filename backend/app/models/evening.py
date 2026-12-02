from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UTCDateTime, string_enum, utcnow


class EveningStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class QueueStatus(StrEnum):
    WAITING = "waiting"
    ON_HOLD = "on_hold"
    PLAYING = "playing"
    DONE = "done"
    REMOVED = "removed"


class Evening(Base):
    __tablename__ = "evenings"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    status: Mapped[EveningStatus] = mapped_column(
        string_enum(EveningStatus), default=EveningStatus.OPEN, index=True
    )
    opened_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    end_time: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    # Arrêt différé : la chanson en cours va jusqu'au bout, mais l'enchaînement
    # automatique ne charge pas la suivante tout seul (section 8).
    stop_after_current: Mapped[bool] = mapped_column(default=False, server_default=text("0"))


class Singer(Base):
    __tablename__ = "singers"

    id: Mapped[int] = mapped_column(primary_key=True)
    evening_id: Mapped[int] = mapped_column(ForeignKey("evenings.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    # Identifiant d'appareil, propre au mode autonome (section 4) : nul pour un
    # chanteur créé par l'animateur. La rotation de la file se fait sur ce champ,
    # pas sur `name`, pour que deux clients du même prénom restent distincts.
    device_id: Mapped[str | None] = mapped_column(String(64), default=None, index=True)


class QueueEntry(Base):
    __tablename__ = "queue_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    evening_id: Mapped[int] = mapped_column(ForeignKey("evenings.id"), index=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"))
    singer_id: Mapped[int] = mapped_column(ForeignKey("singers.id"), index=True)
    status: Mapped[QueueStatus] = mapped_column(
        string_enum(QueueStatus), default=QueueStatus.WAITING, index=True
    )
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    # Repère pour le tri par ancienneté d'attente : remis à l'heure courante
    # quand une entrée en attente spéciale est reprise (section 8).
    waiting_since: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    # Position imposée par un déplacement manuel de l'animateur : le tri
    # automatique ne réévalue jamais une entrée épinglée (section 3).
    manual_position: Mapped[int | None] = mapped_column(default=None)
    played_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
