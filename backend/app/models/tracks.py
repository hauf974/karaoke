from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, string_enum, utcnow


class TrackStatus(StrEnum):
    READY = "ready"
    LYRICS_MISSING = "lyrics_missing"
    TO_CHECK = "to_check"


class TrackSource(StrEnum):
    SERVER_PIPELINE = "server_pipeline"
    LOCAL_BUNDLE = "local_bundle"


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255))
    duration_seconds: Mapped[float] = mapped_column(Float)
    vocal_path: Mapped[str] = mapped_column(String(512))
    instrumental_path: Mapped[str] = mapped_column(String(512))
    lyrics_path: Mapped[str | None] = mapped_column(String(512), default=None)
    status: Mapped[TrackStatus] = mapped_column(string_enum(TrackStatus))
    source: Mapped[TrackSource] = mapped_column(string_enum(TrackSource))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
