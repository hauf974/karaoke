import pytest

from app.models import ImportChannel, ImportJob, ImportStatus
from app.song_requests import TrackAlreadyInLibrary, create_song_request
from tests.conftest import REMOTE_PASSWORD

REQUESTS_URL = "/api/remote/requests"


@pytest.fixture
def remote(client):
    assert client.post("/api/remote/login", json={"password": REMOTE_PASSWORD}).status_code == 200
    return client


def test_remote_request_requires_remote_session(client):
    assert client.post(REQUESTS_URL, json={"artist": "A", "title": "B"}).status_code == 401


def test_remote_request_creates_animator_demand_without_evening(remote):
    response = remote.post(
        REQUESTS_URL, json={"artist": " Kevin MacLeod ", "title": "Impact Moderato"}
    )
    assert response.status_code == 201
    body = response.json()
    assert body["artist"] == "Kevin MacLeod"
    with remote.app.state.session_factory() as session:
        job = session.get(ImportJob, body["id"])
        assert job.channel == ImportChannel.ANIMATOR
        assert job.status == ImportStatus.PENDING
        assert job.requested_by_device_id is None


def test_remote_request_merges_duplicates(remote):
    first = remote.post(REQUESTS_URL, json={"artist": "Kevin MacLeod", "title": "Impact Moderato"})
    second = remote.post(REQUESTS_URL, json={"artist": "kévin macleod", "title": "IMPACT MODERATO"})
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]


def test_remote_request_rejects_track_in_library(remote, make_track):
    track = make_track(artist="Kevin MacLeod", title="Impact Moderato")
    response = remote.post(
        REQUESTS_URL, json={"artist": "kevin macleod", "title": "impact moderato"}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "track_exists", "track_id": track.id}


def test_remote_request_rejects_blank_fields(remote):
    assert remote.post(REQUESTS_URL, json={"artist": "  ", "title": "B"}).status_code == 422


def test_create_song_request_ignores_finished_requests(client):
    with client.app.state.session_factory() as session:
        done = ImportJob(
            artist="A", title="B", status=ImportStatus.DONE, channel=ImportChannel.ADMIN
        )
        session.add(done)
        session.commit()
        job = create_song_request(session, artist="a", title="b", channel=ImportChannel.ANIMATOR)
        session.commit()
        assert job.id != done.id
        assert job.channel == ImportChannel.ANIMATOR


def test_create_song_request_raises_when_track_exists(client, make_track):
    track = make_track(artist="Édith Piaf", title="La Vie en rose")
    with client.app.state.session_factory() as session:
        with pytest.raises(TrackAlreadyInLibrary) as raised:
            create_song_request(
                session, artist="edith piaf", title="la vie en rose", channel=ImportChannel.ANIMATOR
            )
    assert raised.value.track_id == track.id
