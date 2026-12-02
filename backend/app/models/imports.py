from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UTCDateTime, string_enum, utcnow


class ImportStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"
    LYRICS_MISSING = "lyrics_missing"


class ImportChannel(StrEnum):
    ADMIN = "admin"
    ANIMATOR = "animator"
    CLIENT = "client"
    BATCH = "batch"


class ImportJob(Base):
    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    youtube_url: Mapped[str | None] = mapped_column(String(512), default=None)
    artist: Mapped[str | None] = mapped_column(String(255), default=None)
    title: Mapped[str | None] = mapped_column(String(255), default=None)
    status: Mapped[ImportStatus] = mapped_column(
        string_enum(ImportStatus), default=ImportStatus.PENDING, index=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )
    track_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracks.id"), default=None
    )
    channel: Mapped[ImportChannel] = mapped_column(
        string_enum(ImportChannel),
        default=ImportChannel.ADMIN,
        server_default=ImportChannel.ADMIN.value,
        index=True,
    )
    # UUID de l'agent local en charge de la demande. Pas de clé étrangère :
    # l'agent peut disparaître sans casser la demande.
    assigned_agent_id: Mapped[str | None] = mapped_column(
        String(64), default=None, index=True
    )
    locked_until: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), default=None, index=True
    )
    attempts: Mapped[int] = mapped_column(
        default=0, server_default=text("0")
    )
    # Appareil client à l'origine de la demande (section 5, mode autonome) : nul
    # pour les autres canaux. Sert à afficher « mes demandes en cours » côté
    # client, pas une clé étrangère (l'appareil n'est pas une entité en base).
    requested_by_device_id: Mapped[str | None] = mapped_column(
        String(64), default=None, index=True
    )
