from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UTCDateTime, utcnow


class SongPlay(Base):
    """Mémoire des soirées (section 11) : une ligne par chanson lancée à l'écran.

    Conservée d'une soirée à l'autre, elle survit à la suppression de la soirée,
    de l'entrée de file ou de la piste (clés étrangères remises à NULL par
    SQLite) : les instantanés artiste, titre et prénom suffisent au futur bilan.
    """

    __tablename__ = "song_plays"

    id: Mapped[int] = mapped_column(primary_key=True)
    evening_id: Mapped[int | None] = mapped_column(
        ForeignKey("evenings.id", ondelete="SET NULL"), index=True
    )
    # Unique quand renseigné (SQLite tolère plusieurs NULL) : une entrée remise
    # en file (« Attendre », redémarrage du serveur) n'est jamais comptée deux fois.
    queue_entry_id: Mapped[int | None] = mapped_column(
        ForeignKey("queue_entries.id", ondelete="SET NULL"), unique=True
    )
    track_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracks.id", ondelete="SET NULL"), index=True
    )
    artist: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255))
    singer_name: Mapped[str] = mapped_column(String(255))
    played_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
