from contextlib import nullcontext
from datetime import timedelta

import pytest

from app.db import create_db_engine, create_session_factory, initialise_schema
from app.evening_service import (
    EVENING_MAX_HOURS,
    EveningAlreadyOpenError,
    can_still_accept,
    close_evening,
    close_expired_evenings,
    estimate_queue_end,
    open_evening,
    recover_interrupted_songs,
)
from app.models import EveningStatus, QueueStatus, Track, TrackSource, TrackStatus
from app.models.base import utcnow
from app.queue import add_to_queue, get_or_create_singer, mark_playing


@pytest.fixture
def session():
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    with create_session_factory(engine)() as db_session:
        yield db_session
    engine.dispose()


def make_track(session, duration_seconds: float = 180.0) -> Track:
    track = Track(
        artist="Artiste",
        title="Titre",
        duration_seconds=duration_seconds,
        vocal_path="a/vocal.opus",
        instrumental_path="a/instrumental.opus",
        status=TrackStatus.READY,
        source=TrackSource.SERVER_PIPELINE,
    )
    session.add(track)
    session.flush()
    return track


def test_open_evening_generates_a_session_code(session):
    evening = open_evening(session)
    assert evening.session_code
    assert evening.status is EveningStatus.OPEN
    assert evening.end_time is None
    assert evening.stop_after_current is False


def test_open_evening_rejects_a_second_open_evening(session):
    open_evening(session)
    with pytest.raises(EveningAlreadyOpenError):
        open_evening(session)


def test_close_evening_sets_status_and_timestamp(session):
    evening = open_evening(session)
    close_evening(evening)
    assert evening.status is EveningStatus.CLOSED
    assert evening.closed_at is not None


def test_close_expired_evenings_closes_after_twelve_hours(session):
    from app.models import Evening

    evening = Evening(
        session_code="OLD12345",
        opened_at=utcnow() - timedelta(hours=EVENING_MAX_HOURS, minutes=1),
    )
    session.add(evening)
    session.commit()

    closed_count = close_expired_evenings(lambda: nullcontext(session))
    assert closed_count == 1
    assert evening.status is EveningStatus.CLOSED


def test_close_expired_evenings_leaves_recent_evenings_open(session):
    from app.models import Evening

    evening = Evening(session_code="NEW12345")
    session.add(evening)
    session.commit()

    closed_count = close_expired_evenings(lambda: nullcontext(session))
    assert closed_count == 0
    assert evening.status is EveningStatus.OPEN


def test_recover_interrupted_songs_requeues_playing_entry(session):
    evening = open_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    entry = add_to_queue(session, evening, track_id=make_track(session).id, singer=singer)
    mark_playing(entry)
    session.commit()

    recovered = recover_interrupted_songs(session)

    assert recovered == 1
    session.refresh(entry)
    assert entry.status is QueueStatus.WAITING
    assert entry.manual_position == 0


def test_estimate_queue_end_sums_durations_and_gaps(session):
    evening = open_evening(session)
    singer = get_or_create_singer(session, evening, "Kevin")
    add_to_queue(session, evening, track_id=make_track(session, 180.0).id, singer=singer)
    add_to_queue(session, evening, track_id=make_track(session, 120.0).id, singer=singer)
    now = utcnow()

    estimated = estimate_queue_end(session, evening, inter_song_wait_seconds=10, now=now)

    assert estimated == now + timedelta(seconds=180 + 10 + 120 + 10)


def test_estimate_queue_end_is_now_when_queue_is_empty(session):
    evening = open_evening(session)
    now = utcnow()
    assert estimate_queue_end(session, evening, inter_song_wait_seconds=10, now=now) == now


def test_can_still_accept_without_end_time(session):
    evening = open_evening(session)
    assert can_still_accept(evening, utcnow() + timedelta(hours=5)) is True


def test_can_still_accept_with_end_time(session):
    now = utcnow()
    evening = open_evening(session, end_time=now + timedelta(minutes=30))
    assert can_still_accept(evening, now + timedelta(minutes=10)) is True
    assert can_still_accept(evening, now + timedelta(minutes=40)) is False
