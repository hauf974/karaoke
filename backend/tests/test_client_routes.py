from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

CLIENT_URL = "/api/client"
EVENING_URL = "/api/remote/evening"
ADMIN_SETTINGS_URL = "/api/admin/settings"


@pytest.fixture
def admin(client):
    admin_client = TestClient(client.app)
    response = admin_client.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
    assert response.status_code == 200
    return admin_client


@pytest.fixture
def remote(client):
    remote_client = TestClient(client.app)
    response = remote_client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert response.status_code == 200
    return remote_client


@pytest.fixture
def autonomous_evening(admin, remote):
    admin.put(ADMIN_SETTINGS_URL, json={"autonomous_mode": True})
    return remote.post(f"{EVENING_URL}/open", json={}).json()


def join(device, code: str, name: str = "Marie"):
    return device.post(f"{CLIENT_URL}/join", json={"code": code, "name": name})


def test_state_without_autonomous_mode_is_quiet(client):
    response = client.get(f"{CLIENT_URL}/state")
    assert response.status_code == 200
    assert response.json() == {
        "autonomous_mode": False,
        "evening_open": False,
        "accepting": False,
        "registered": False,
        "singer_name": None,
    }


def test_state_reflects_autonomous_mode_and_open_evening(client, autonomous_evening):
    body = client.get(f"{CLIENT_URL}/state").json()
    assert body["autonomous_mode"] is True
    assert body["evening_open"] is True
    assert body["accepting"] is True
    assert body["registered"] is False
    # Le code de session n'est jamais renvoyé par une route non authentifiée.
    assert "session_code" not in body


def test_join_rejects_wrong_code(client, autonomous_evening):
    response = join(client, "WRONG00")
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "wrong_code"


def test_join_rejects_animator_mode(client, remote):
    opened = remote.post(f"{EVENING_URL}/open", json={}).json()
    response = join(client, opened["session_code"])
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_autonomous"


def test_join_rejects_without_open_evening(client, admin):
    admin.put(ADMIN_SETTINGS_URL, json={"autonomous_mode": True})
    response = join(client, "ABCD1234")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "no_evening"


def test_join_then_state_reflects_registration(client, autonomous_evening):
    response = join(client, autonomous_evening["session_code"], "Marie")
    assert response.status_code == 201
    assert response.json()["registered"] is True
    assert response.json()["singer_name"] == "Marie"

    state = client.get(f"{CLIENT_URL}/state").json()
    assert state["registered"] is True
    assert state["singer_name"] == "Marie"


def test_protected_routes_require_registration(client, autonomous_evening):
    assert client.get(f"{CLIENT_URL}/tracks").status_code == 401
    assert client.post(f"{CLIENT_URL}/queue", json={"track_id": 1}).status_code == 401
    assert (
        client.post(f"{CLIENT_URL}/requests", json={"artist": "A", "title": "B"}).status_code
        == 401
    )
    assert client.get(f"{CLIENT_URL}/mine").status_code == 401


def test_search_tracks_excludes_to_check(client, autonomous_evening, make_track):
    from app.models import TrackStatus

    ready = make_track(artist="Kevin MacLeod", title="Impact Moderato")
    to_check = make_track(
        artist="Kevin MacLeod", title="Doublon", status=TrackStatus.TO_CHECK
    )
    join(client, autonomous_evening["session_code"])

    results = client.get(f"{CLIENT_URL}/tracks", params={"q": "kevin"}).json()
    ids = {track["id"] for track in results}
    assert ready.id in ids
    assert to_check.id not in ids


def test_add_to_queue_then_mine(client, autonomous_evening, make_track):
    join(client, autonomous_evening["session_code"])
    track = make_track()

    response = client.post(f"{CLIENT_URL}/queue", json={"track_id": track.id})
    assert response.status_code == 201
    assert response.json()["artist"] == track.artist

    mine = client.get(f"{CLIENT_URL}/mine").json()
    assert [entry["track_id"] for entry in mine["queue"]] == [track.id]
    assert mine["requests"] == []


def test_add_to_queue_rejects_duplicate_track(client, autonomous_evening, make_track):
    join(client, autonomous_evening["session_code"])
    track = make_track()
    assert client.post(f"{CLIENT_URL}/queue", json={"track_id": track.id}).status_code == 201

    duplicate = client.post(f"{CLIENT_URL}/queue", json={"track_id": track.id})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "duplicate_track"


def test_add_to_queue_enforces_limit_per_singer(client, autonomous_evening, make_track):
    join(client, autonomous_evening["session_code"])
    for _ in range(3):
        track = make_track()
        assert client.post(f"{CLIENT_URL}/queue", json={"track_id": track.id}).status_code == 201

    extra = make_track()
    response = client.post(f"{CLIENT_URL}/queue", json={"track_id": extra.id})
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "queue_limit", "limit": 3}


def test_add_to_queue_blocked_after_end_time_but_animator_can_force(
    client, autonomous_evening, remote, make_track
):
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    remote.put(f"{EVENING_URL}/end-time", json={"end_time": past})
    join(client, autonomous_evening["session_code"])
    track = make_track()

    response = client.post(f"{CLIENT_URL}/queue", json={"track_id": track.id})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "evening_full"

    forced = remote.post("/api/remote/queue", json={"track_id": track.id, "singer_name": "Kevin"})
    assert forced.status_code == 201


def test_request_creates_demand_and_merges_duplicates(client, autonomous_evening):
    join(client, autonomous_evening["session_code"])
    first = client.post(
        f"{CLIENT_URL}/requests", json={"artist": "Kevin MacLeod", "title": "Impact Moderato"}
    )
    assert first.status_code == 201

    second = client.post(
        f"{CLIENT_URL}/requests", json={"artist": "kevin macleod", "title": "IMPACT MODERATO"}
    )
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]

    mine = client.get(f"{CLIENT_URL}/mine").json()
    assert len(mine["requests"]) == 1


def test_request_rejects_when_track_already_in_library(client, autonomous_evening, make_track):
    track = make_track(artist="Kevin MacLeod", title="Impact Moderato")
    join(client, autonomous_evening["session_code"])

    response = client.post(
        f"{CLIENT_URL}/requests", json={"artist": "kevin macleod", "title": "impact moderato"}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "track_exists", "track_id": track.id}


def test_two_devices_with_the_same_name_rotate_independently(
    client, autonomous_evening, make_track
):
    second_device = TestClient(client.app)
    join(client, autonomous_evening["session_code"], "Marie")
    join(second_device, autonomous_evening["session_code"], "Marie")

    first_entry = client.post(f"{CLIENT_URL}/queue", json={"track_id": make_track().id}).json()
    second_entry = second_device.post(
        f"{CLIENT_URL}/queue", json={"track_id": make_track().id}
    ).json()
    assert first_entry["id"] != second_entry["id"]

    mine_first = client.get(f"{CLIENT_URL}/mine").json()
    mine_second = second_device.get(f"{CLIENT_URL}/mine").json()
    assert [entry["id"] for entry in mine_first["queue"]] == [first_entry["id"]]
    assert [entry["id"] for entry in mine_second["queue"]] == [second_entry["id"]]


def test_closing_the_evening_requires_rejoining(client, autonomous_evening, remote, make_track):
    join(client, autonomous_evening["session_code"])
    client.post(f"{CLIENT_URL}/queue", json={"track_id": make_track().id})

    remote.post(f"{EVENING_URL}/close")
    state = client.get(f"{CLIENT_URL}/state").json()
    assert state["evening_open"] is False
    assert state["registered"] is False

    new_evening = remote.post(f"{EVENING_URL}/open", json={}).json()
    rejoin = join(client, new_evening["session_code"], "Marie2").json()
    assert rejoin["registered"] is True
    assert rejoin["singer_name"] == "Marie2"

    # Nouvelle soirée : aucune chanson en attente héritée de la précédente.
    mine = client.get(f"{CLIENT_URL}/mine").json()
    assert mine["queue"] == []
