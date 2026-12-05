import re
import unicodedata
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Float, String, text
from sqlalchemy.orm import Mapped, mapped_column, validates

from .base import Base, UTCDateTime, string_enum, utcnow


class TrackStatus(StrEnum):
    READY = "ready"
    LYRICS_MISSING = "lyrics_missing"
    TO_CHECK = "to_check"


class TrackSource(StrEnum):
    SERVER_PIPELINE = "server_pipeline"
    LOCAL_BUNDLE = "local_bundle"


# Ligatures que NFKD ne décompose pas : sans elles, « cœur » deviendrait « cur ».
_LIGATURES = str.maketrans({"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE", "ß": "ss"})
# Tout ce qui n'est ni lettre ni chiffre sépare deux mots : apostrophe droite ou
# typographique (« j’ai » du clavier d'iPhone), tiret, ponctuation, espaces.
_SEPARATORS = re.compile(r"[\W_]+")


def fold(text: str) -> str:
    """Réduit en mots ASCII minuscules sans accents, séparés d'une espace.

    Seule normalisation de la recherche, appliquée à l'identique à la saisie,
    aux colonnes repliées et aux paroles indexées : « je l’aime » et
    « Je l'aime » donnent tous deux « je l aime ».
    """
    decomposed = unicodedata.normalize("NFKD", text.translate(_LIGATURES))
    letters = "".join(char for char in decomposed if not unicodedata.combining(char))
    words = _SEPARATORS.sub(" ", letters.lower())
    return " ".join(words.encode("ascii", "ignore").decode("ascii").split())


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255))
    # Colonnes repliées (sans accent, en minuscules) pour la recherche. Tenues à
    # jour par les validateurs ci-dessous, jamais écrites directement ailleurs.
    artist_folded: Mapped[str] = mapped_column(String(255), index=True, default="")
    title_folded: Mapped[str] = mapped_column(String(255), index=True, default="")
    duration_seconds: Mapped[float] = mapped_column(Float)
    vocal_path: Mapped[str] = mapped_column(String(512))
    instrumental_path: Mapped[str] = mapped_column(String(512))
    lyrics_path: Mapped[str | None] = mapped_column(String(512), default=None)
    # Correction manuelle de synchronisation : les paroles de LRCLIB sont calées
    # sur l'édition commerciale du morceau, pas sur le rip YouTube importé.
    lyrics_offset_ms: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    status: Mapped[TrackStatus] = mapped_column(string_enum(TrackStatus))
    source: Mapped[TrackSource] = mapped_column(string_enum(TrackSource))
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow
    )

    @validates("artist")
    def _fold_artist(self, _key: str, value: str) -> str:
        self.artist_folded = fold(value)
        return value

    @validates("title")
    def _fold_title(self, _key: str, value: str) -> str:
        self.title_folded = fold(value)
        return value
