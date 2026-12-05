import asyncio
from contextlib import nullcontext

import pytest
from sqlalchemy import delete, select

from app.db import create_db_engine, create_session_factory, initialise_schema
from app.evening_service import advance_evening, open_evening, recover_interrupted_songs
from app.history import play_counts, record_play
from app.models import (
    Evening,
    QueueEntry,
    QueueStatus,
    Singer,
    SongPlay,
    Track,
    TrackSource,
    TrackStatus,
)
from app.playback import PlaybackHub
from app.queue import add_to_queue, get_or_create_singer, mark_playing
from tests.conftest import REMOTE_PASSWORD


@pytest.fixture
def session():
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    with create_session_factory(engine)() as db_session:
        yield db_session
    engine.dispose()


def make_track(session, artist="Francis Cabrel", title="Je l'aime à mourir") -> Track:
    track = Track(
        artist=artist,
        title=title,
        duration_seconds=180.0,
        vocal_path="a/vocal.opus",
        instrumental_path="a/instrumental.opus",
        status=TrackStatus.READY,
        source=TrackSource.SERVER_PIPELINE,
    )
    session.add(track)
    session.flush()
    return track


def playing_entry(session, evening, track, singer_name="Kevin") -> QueueEntry:
    singer = get_or_create_singer(session, evening, singer_name)
    entry = add_to_queue(session, evening, track_id=track.id, singer=singer)
    mark_playing(entry)
    return entry


def plays(session) -> list[SongPlay]:
    return list(session.scalars(select(SongPlay).order_by(SongPlay.id)))


def test_record_play_snapshots_track_and_singer(session):
    evening = open_evening(session)
    track = make_track(session)
    entry = playing_entry(session, evening, track)

    record_play(session, entry)

    [play] = plays(session)
    assert (play.evening_id, play.queue_entry_id, play.track_id) == (
        evening.id,
        entry.id,
        track.id,
    )
    assert (play.artist, play.title, play.singer_name) == (
        "Francis Cabrel",
        "Je l'aime à mourir",
        "Kevin",
    )
    assert play.played_at == entry.played_at


def test_record_play_is_idempotent_per_queue_entry(session):
    evening = open_evening(session)
    entry = playing_entry(session, evening, make_track(session))

    record_play(session, entry)
    record_play(session, entry)

    assert len(plays(session)) == 1


def test_history_survives_deletion_of_track_entry_and_evening(session):
    evening = open_evening(session)
    track = make_track(session)
    entry = playing_entry(session, evening, track)
    record_play(session, entry)
    session.commit()

    session.execute(delete(QueueEntry))
    session.execute(delete(Track))
    session.execute(delete(Singer))
    session.execute(delete(Evening))
    session.commit()
    session.expire_all()

    [play] = plays(session)
    assert (play.evening_id, play.queue_entry_id, play.track_id) == (None, None, None)
    assert play.title == "Je l'aime à mourir"


def test_play_counts_aggregates_history(session):
    evening = open_evening(session)
    popular, rare = make_track(session, title="A"), make_track(session, title="B")
    for name in ("Kevin", "Julie"):
        entry = playing_entry(session, evening, popular, name)
        record_play(session, entry)
        # Une même piste peut revenir dans la soirée une fois la précédente retirée.
        entry.status = QueueStatus.REMOVED
    record_play(session, playing_entry(session, evening, rare, "Léa"))

    assert play_counts(session) == {popular.id: 2, rare.id: 1}


def test_advance_records_each_entry_once_even_after_restart(session):
    hub = PlaybackHub(lambda: nullcontext(session))
    evening = open_evening(session)
    track = make_track(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    add_to_queue(session, evening, track_id=track.id, singer=singer)
    session.commit()

    asyncio.run(advance_evening(session, evening, hub, respect_stop_flag=False))
    # Redémarrage du serveur : l'entrée en cours repasse en tête de file et
    # rejoue depuis le début, sans compter un second passage.
    recover_interrupted_songs(session)
    asyncio.run(advance_evening(session, evening, hub, respect_stop_flag=False))

    assert len(plays(session)) == 1


@pytest.fixture
def remote(client):
    assert client.post("/api/remote/login", json={"password": REMOTE_PASSWORD}).status_code == 200
    client.post("/api/remote/evening/open", json={})
    return client


def test_advance_route_records_play_but_seek_does_not(remote, make_track):
    track = make_track()
    remote.post("/api/remote/queue", json={"track_id": track.id, "singer_name": "Kevin"})

    assert remote.post("/api/remote/queue/advance").status_code == 200
    # « Reprendre depuis le début » passe par la commande `seek` du WebSocket.
    with remote.websocket_connect("/api/playback/ws") as websocket:
        websocket.receive_json()
        websocket.send_json({"type": "seek", "position_seconds": 0})
        websocket.receive_json()

    with remote.app.state.session_factory() as session:
        assert [(p.track_id, p.singer_name) for p in plays(session)] == [(track.id, "Kevin")]
