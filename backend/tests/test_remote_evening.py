from datetime import datetime, timezone

import pytest

from tests.conftest import REMOTE_PASSWORD

URL = "/api/remote/evening"


@pytest.fixture
def remote(client):
    response = client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert response.status_code == 200
    return client


def test_get_without_open_evening_is_404(remote):
    assert remote.get(URL).status_code == 404


def test_actions_reject_anonymous(client):
    assert client.get(URL).status_code == 401
    assert client.post(f"{URL}/open", json={}).status_code == 401
    assert client.post(f"{URL}/close").status_code == 401


def test_open_then_get(remote):
    response = remote.post(f"{URL}/open", json={})
    assert response.status_code == 201
    body = response.json()
    assert body["session_code"]
    assert body["stop_after_current"] is False
    assert body["end_time"] is None
    assert body["queue_length"] == 0
    assert body["accepting"] is True

    assert remote.get(URL).json()["session_code"] == body["session_code"]


def test_open_twice_is_rejected(remote):
    remote.post(f"{URL}/open", json={})
    response = remote.post(f"{URL}/open", json={})
    assert response.status_code == 409


def test_close_then_get_is_404(remote):
    remote.post(f"{URL}/open", json={})
    response = remote.post(f"{URL}/close")
    assert response.status_code == 200
    assert remote.get(URL).status_code == 404


def test_close_without_open_evening_is_404(remote):
    assert remote.post(f"{URL}/close").status_code == 404


def test_reopen_after_close(remote):
    first = remote.post(f"{URL}/open", json={}).json()
    remote.post(f"{URL}/close")
    second = remote.post(f"{URL}/open", json={}).json()
    assert second["session_code"] != first["session_code"]


def test_end_time_can_be_set_then_cleared(remote):
    remote.post(f"{URL}/open", json={})

    response = remote.put(f"{URL}/end-time", json={"end_time": "2026-12-02T00:00:00Z"})
    assert response.status_code == 200
    returned = datetime.fromisoformat(response.json()["end_time"].replace("Z", "+00:00"))
    assert returned == datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)

    response = remote.put(f"{URL}/end-time", json={"end_time": None})
    assert response.json()["end_time"] is None


def test_stop_after_current_toggle(remote):
    remote.post(f"{URL}/open", json={})

    response = remote.post(f"{URL}/stop-after-current", json={"enabled": True})
    assert response.status_code == 200
    assert response.json()["stop_after_current"] is True

    response = remote.post(f"{URL}/stop-after-current", json={"enabled": False})
    assert response.json()["stop_after_current"] is False


def test_accepting_is_false_once_end_time_would_be_exceeded(remote):
    remote.post(f"{URL}/open", json={"end_time": "2026-12-01T00:00:00Z"})
    body = remote.get(URL).json()
    assert body["accepting"] is False
