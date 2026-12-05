from collections.abc import Iterator
from pathlib import Path

from fastapi import Request
from sqlalchemy import Engine, create_engine, event, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .lyrics_index import create_lyrics_index
from .models import Base, Track
from .models.tracks import fold


def create_db_engine(target: Path | str) -> Engine:
    if isinstance(target, Path):
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{target}"
    else:
        url = target

    options: dict = {"connect_args": {"check_same_thread": False}}
    if url in ("sqlite://", "sqlite:///:memory:"):
        options["poolclass"] = StaticPool

    engine = create_engine(url, **options)

    @event.listens_for(engine, "connect")
    def _configure_connection(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode = WAL;")
        cursor.execute("PRAGMA synchronous = NORMAL;")
        cursor.execute("PRAGMA foreign_keys = ON;")
        cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def initialise_schema(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    # Table virtuelle FTS5 : hors de portée de `create_all`.
    with engine.begin() as connection:
        create_lyrics_index(connection)


# Colonnes ajoutées après le jalon 1, par table, avec l'index éventuel.
_SCHEMA_MIGRATIONS: dict[str, tuple[tuple[str, str, str | None], ...]] = {
    "import_jobs": (
        ("channel", "VARCHAR(32) NOT NULL DEFAULT 'admin'", "ix_import_jobs_channel"),
        ("assigned_agent_id", "VARCHAR(64)", "ix_import_jobs_assigned_agent_id"),
        ("locked_until", "DATETIME", "ix_import_jobs_locked_until"),
        ("attempts", "INTEGER NOT NULL DEFAULT 0", None),
        (
            "requested_by_device_id",
            "VARCHAR(64)",
            "ix_import_jobs_requested_by_device_id",
        ),
        ("bypass_reliability_check", "BOOLEAN NOT NULL DEFAULT 0", None),
        ("alerted", "BOOLEAN NOT NULL DEFAULT 0", None),
    ),
    "tracks": (
        ("artist_folded", "VARCHAR(255) NOT NULL DEFAULT ''", "ix_tracks_artist_folded"),
        ("title_folded", "VARCHAR(255) NOT NULL DEFAULT ''", "ix_tracks_title_folded"),
        ("lyrics_offset_ms", "INTEGER NOT NULL DEFAULT 0", None),
    ),
    "singers": (
        ("device_id", "VARCHAR(64)", "ix_singers_device_id"),
    ),
}


def apply_schema_migrations(engine: Engine) -> None:
    """Ajoute les colonnes manquantes aux tables existantes. Idempotent."""
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table, columns in _SCHEMA_MIGRATIONS.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition, index in columns:
                if name not in existing:
                    connection.execute(
                        text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
                    )
                if index is not None:
                    connection.execute(
                        text(f"CREATE INDEX IF NOT EXISTS {index} ON {table} ({name})")
                    )
    _backfill_track_folded_columns(engine)


def _backfill_track_folded_columns(engine: Engine) -> None:
    """Recalcule artist_folded et title_folded quand ils diffèrent de `fold`.

    Couvre les pistes migrées depuis une base antérieure (colonnes vides) comme
    un changement de `fold` lui-même (sprint 2 : ligatures et apostrophes).
    """
    with Session(engine) as session:
        changed = False
        for track in session.scalars(select(Track)):
            artist_folded, title_folded = fold(track.artist), fold(track.title)
            if (track.artist_folded, track.title_folded) != (artist_folded, title_folded):
                track.artist_folded, track.title_folded = artist_folded, title_folded
                changed = True
        if changed:
            session.commit()


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session
