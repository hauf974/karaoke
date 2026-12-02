from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.db import (
    apply_schema_migrations,
    create_db_engine,
    create_session_factory,
    initialise_schema,
)
from app.models import (
    Evening,
    EveningStatus,
    ImportChannel,
    ImportJob,
    ImportStatus,
    KeyValue,
    LocalAgent,
    QueueEntry,
    QueueStatus,
    Singer,
    Track,
    TrackSource,
    TrackStatus,
)


@pytest.fixture
def session():
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    with create_session_factory(engine)() as db_session:
        yield db_session
    engine.dispose()


def make_track(**overrides) -> Track:
    values = dict(
        artist="Artiste",
        title="Titre",
        duration_seconds=181.5,
        vocal_path="artiste/titre/vocal.opus",
        instrumental_path="artiste/titre/instrumental.opus",
        status=TrackStatus.READY,
        source=TrackSource.SERVER_PIPELINE,
    )
    values.update(overrides)
    return Track(**values)


def test_schema_creates_the_three_tables(session):
    names = set(inspect(session.get_bind()).get_table_names())
    assert {"import_jobs", "tracks", "settings"} <= names


def test_track_roundtrip(session):
    session.add(make_track(lyrics_path="artiste/titre/lyrics.lrc"))
    session.commit()

    track = session.scalars(select(Track)).one()
    assert track.id == 1
    assert track.duration_seconds == 181.5
    assert track.lyrics_path == "artiste/titre/lyrics.lrc"
    assert track.status is TrackStatus.READY
    assert track.source is TrackSource.SERVER_PIPELINE
    assert track.created_at is not None


def test_track_lyrics_path_is_optional(session):
    session.add(make_track(status=TrackStatus.LYRICS_MISSING))
    session.commit()
    assert session.scalars(select(Track)).one().lyrics_path is None


def test_import_job_defaults_to_pending(session):
    session.add(ImportJob(youtube_url="https://www.youtube.com/watch?v=abc"))
    session.commit()

    job = session.scalars(select(ImportJob)).one()
    assert job.status is ImportStatus.PENDING
    assert job.artist is None
    assert job.track_id is None
    assert job.created_at is not None
    assert job.bypass_reliability_check is False
    assert job.alerted is False


def test_import_job_accepts_to_check_and_blocked(session):
    session.add(ImportJob(artist="A", title="T", status=ImportStatus.TO_CHECK))
    session.add(ImportJob(artist="A", title="T2", status=ImportStatus.BLOCKED))
    session.commit()

    statuses = {job.status for job in session.scalars(select(ImportJob))}
    assert statuses == {ImportStatus.TO_CHECK, ImportStatus.BLOCKED}


def test_import_job_links_to_track(session):
    track = make_track()
    session.add(track)
    session.flush()
    session.add(
        ImportJob(
            artist="Artiste",
            title="Titre",
            status=ImportStatus.DONE,
            track_id=track.id,
        )
    )
    session.commit()

    assert session.scalars(select(ImportJob)).one().track_id == track.id


def test_import_job_rejects_unknown_track(session):
    session.add(ImportJob(artist="A", title="T", track_id=999))
    with pytest.raises(IntegrityError):
        session.commit()


def test_stored_enum_values_are_the_documented_strings(session):
    session.add(ImportJob(artist="A", title="T", status=ImportStatus.LYRICS_MISSING))
    session.commit()
    raw = session.execute(text("SELECT status FROM import_jobs")).scalar_one()
    assert raw == "lyrics_missing"


def test_key_value_roundtrip(session):
    session.add(KeyValue(key="processing_location", value="server"))
    session.commit()
    assert session.get(KeyValue, "processing_location").value == "server"


def test_file_database_uses_wal_and_foreign_keys(tmp_path: Path):
    engine = create_db_engine(tmp_path / "data" / "karaoke.sqlite")
    initialise_schema(engine)
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA journal_mode")).scalar_one() == "wal"
        assert connection.execute(text("PRAGMA synchronous")).scalar_one() == 1
        assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
    engine.dispose()


def test_app_startup_creates_the_tables(client):
    names = set(inspect(client.app.state.engine).get_table_names())
    assert {"import_jobs", "tracks", "settings"} <= names


def test_datetimes_come_back_as_utc(session):
    session.add(ImportJob(artist="A", title="T"))
    session.commit()
    session.expire_all()
    job = session.scalars(select(ImportJob)).one()
    assert job.created_at.utcoffset().total_seconds() == 0
    assert job.updated_at.utcoffset().total_seconds() == 0


def test_import_job_defaults_to_admin_channel_without_agent(session):
    session.add(ImportJob(artist="A", title="T"))
    session.commit()

    job = session.scalars(select(ImportJob)).one()
    assert job.channel is ImportChannel.ADMIN
    assert job.assigned_agent_id is None
    assert job.locked_until is None
    assert job.attempts == 0
    raw = session.execute(text("SELECT channel FROM import_jobs")).scalar_one()
    assert raw == "admin"


def test_import_job_keeps_an_explicit_channel_and_lock(session):
    until = datetime(2026, 12, 1, 20, 0, tzinfo=UTC)
    session.add(
        ImportJob(
            artist="A",
            title="T",
            channel=ImportChannel.CLIENT,
            assigned_agent_id="agent-1",
            locked_until=until,
            attempts=2,
        )
    )
    session.commit()
    session.expire_all()

    job = session.scalars(select(ImportJob)).one()
    assert job.channel is ImportChannel.CLIENT
    assert job.assigned_agent_id == "agent-1"
    assert job.locked_until == until
    assert job.attempts == 2


def test_local_agent_roundtrip(session):
    session.add(LocalAgent(id="3f2b9c1e-0000-4000-8000-000000000001", name="portable-ab12"))
    session.commit()
    session.expire_all()

    agent = session.get(LocalAgent, "3f2b9c1e-0000-4000-8000-000000000001")
    assert agent.name == "portable-ab12"
    assert agent.first_seen.utcoffset().total_seconds() == 0
    assert agent.last_seen.utcoffset().total_seconds() == 0
    assert "local_agents" in inspect(session.get_bind()).get_table_names()


JOBS_BEFORE_JALON_2 = """
CREATE TABLE import_jobs (
    id INTEGER NOT NULL PRIMARY KEY,
    youtube_url VARCHAR(512),
    artist VARCHAR(255),
    title VARCHAR(255),
    status VARCHAR(32) NOT NULL,
    error_message TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    track_id INTEGER
)
"""


def test_migrations_upgrade_a_jalon_1_database(tmp_path: Path):
    engine = create_db_engine(tmp_path / "karaoke.sqlite")
    with engine.begin() as connection:
        connection.execute(text(JOBS_BEFORE_JALON_2))
        connection.execute(
            text(
                "INSERT INTO import_jobs (artist, title, status, created_at, updated_at) "
                "VALUES ('A', 'T', 'done', '2026-11-30 20:00:00', '2026-11-30 20:00:00')"
            )
        )
    initialise_schema(engine)
    apply_schema_migrations(engine)

    inspector = inspect(engine)
    model_columns = {column.name for column in ImportJob.__table__.columns}
    assert {c["name"] for c in inspector.get_columns("import_jobs")} == model_columns
    indexed = {tuple(index["column_names"]) for index in inspector.get_indexes("import_jobs")}
    assert {("channel",), ("assigned_agent_id",), ("locked_until",)} <= indexed
    with create_session_factory(engine)() as db_session:
        job = db_session.scalars(select(ImportJob)).one()
        assert (job.channel, job.attempts, job.assigned_agent_id) == (
            ImportChannel.ADMIN,
            0,
            None,
        )
    engine.dispose()


def test_schema_creates_the_evening_tables(session):
    names = set(inspect(session.get_bind()).get_table_names())
    assert {"evenings", "singers", "queue_entries"} <= names


def test_schema_creates_the_announcements_table(session):
    names = set(inspect(session.get_bind()).get_table_names())
    assert "announcements" in names


def test_evening_defaults_to_open_without_end_time(session):
    session.add(Evening(session_code="ABCD1234"))
    session.commit()

    evening = session.scalars(select(Evening)).one()
    assert evening.status is EveningStatus.OPEN
    assert evening.closed_at is None
    assert evening.end_time is None
    assert evening.stop_after_current is False
    assert evening.opened_at is not None


def test_evening_session_code_is_unique(session):
    session.add(Evening(session_code="ABCD1234"))
    session.commit()
    session.add(Evening(session_code="ABCD1234", status=EveningStatus.CLOSED))
    with pytest.raises(IntegrityError):
        session.commit()


def test_singer_belongs_to_an_evening(session):
    evening = Evening(session_code="ABCD1234")
    session.add(evening)
    session.flush()
    session.add(Singer(evening_id=evening.id, name="Kevin"))
    session.commit()

    singer = session.scalars(select(Singer)).one()
    assert singer.name == "Kevin"
    assert singer.evening_id == evening.id
    assert singer.created_at is not None
    assert singer.device_id is None


def test_singer_device_id_identifies_a_client(session):
    evening = Evening(session_code="ABCD1234")
    session.add(evening)
    session.flush()
    session.add(Singer(evening_id=evening.id, name="Marie", device_id="appareil-1"))
    session.commit()

    singer = session.scalars(select(Singer)).one()
    assert singer.device_id == "appareil-1"


def test_singer_rejects_unknown_evening(session):
    session.add(Singer(evening_id=999, name="Kevin"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_queue_entry_roundtrip_defaults_to_waiting(session):
    evening = Evening(session_code="ABCD1234")
    session.add(evening)
    session.flush()
    singer = Singer(evening_id=evening.id, name="Kevin")
    session.add(singer)
    track = make_track()
    session.add(track)
    session.flush()

    session.add(QueueEntry(evening_id=evening.id, track_id=track.id, singer_id=singer.id))
    session.commit()

    entry = session.scalars(select(QueueEntry)).one()
    assert entry.status is QueueStatus.WAITING
    assert entry.manual_position is None
    assert entry.played_at is None
    assert entry.done_at is None
    assert entry.requested_at is not None
    assert entry.waiting_since is not None
    raw = session.execute(text("SELECT status FROM queue_entries")).scalar_one()
    assert raw == "waiting"


def test_queue_entry_rejects_unknown_track(session):
    evening = Evening(session_code="ABCD1234")
    session.add(evening)
    session.flush()
    singer = Singer(evening_id=evening.id, name="Kevin")
    session.add(singer)
    session.flush()

    session.add(QueueEntry(evening_id=evening.id, track_id=999, singer_id=singer.id))
    with pytest.raises(IntegrityError):
        session.commit()


def test_queue_entry_can_be_pinned_and_held(session):
    evening = Evening(session_code="ABCD1234")
    session.add(evening)
    session.flush()
    singer = Singer(evening_id=evening.id, name="Kevin")
    session.add(singer)
    track = make_track()
    session.add(track)
    session.flush()

    session.add(
        QueueEntry(
            evening_id=evening.id,
            track_id=track.id,
            singer_id=singer.id,
            status=QueueStatus.ON_HOLD,
            manual_position=0,
        )
    )
    session.commit()

    entry = session.scalars(select(QueueEntry)).one()
    assert entry.status is QueueStatus.ON_HOLD
    assert entry.manual_position == 0


def test_migrations_are_idempotent(tmp_path: Path):
    engine = create_db_engine(tmp_path / "karaoke.sqlite")
    initialise_schema(engine)
    before = [(c["name"], str(c["type"])) for c in inspect(engine).get_columns("import_jobs")]
    apply_schema_migrations(engine)
    apply_schema_migrations(engine)
    after = [(c["name"], str(c["type"])) for c in inspect(engine).get_columns("import_jobs")]
    assert after == before
    engine.dispose()
