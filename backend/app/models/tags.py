from sqlalchemy import Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, validates

from .base import Base
from .tracks import fold

# Association plusieurs à plusieurs (section 5) : supprimée avec la piste ou le
# tag par SQLite (ON DELETE CASCADE), sans relation ORM à entretenir.
track_tags = Table(
    "track_tags",
    Base.metadata,
    Column("track_id", ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Tag(Base):
    """Tag libre d'une piste (« années 80 », « Best of LTN »…). Stockage seul pour l'instant."""

    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    # Unicité insensible à la casse et aux accents : « Années 80 » et
    # « annees 80 » désignent le même tag.
    name_folded: Mapped[str] = mapped_column(String(64), unique=True)

    @validates("name")
    def _fold_name(self, _key: str, value: str) -> str:
        self.name_folded = fold(value)
        return value
