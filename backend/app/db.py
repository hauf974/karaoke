from collections.abc import Iterator
from pathlib import Path

from fastapi import Request
from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .models import Base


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


# Colonnes ajoutées à import_jobs après le jalon 1, avec l'index éventuel.
_IMPORT_JOBS_COLUMNS = (
    ("channel", "VARCHAR(32) NOT NULL DEFAULT 'admin'", "ix_import_jobs_channel"),
    ("assigned_agent_id", "VARCHAR(64)", "ix_import_jobs_assigned_agent_id"),
    ("locked_until", "DATETIME", "ix_import_jobs_locked_until"),
    ("attempts", "INTEGER NOT NULL DEFAULT 0", None),
)


def apply_schema_migrations(engine: Engine) -> None:
    """Ajoute à une base du jalon 1 les colonnes de gestion des agents. Idempotent."""
    existing = {column["name"] for column in inspect(engine).get_columns("import_jobs")}
    with engine.begin() as connection:
        for name, definition, index in _IMPORT_JOBS_COLUMNS:
            if name not in existing:
                connection.execute(
                    text(f"ALTER TABLE import_jobs ADD COLUMN {name} {definition}")
                )
            if index is not None:
                connection.execute(
                    text(f"CREATE INDEX IF NOT EXISTS {index} ON import_jobs ({name})")
                )


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session
