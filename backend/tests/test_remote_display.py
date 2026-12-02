import pytest

from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

DISPLAY_SETTINGS_URL = "/api/remote/display-settings"
ADMIN_SETTINGS_URL = "/api/admin/settings"


@pytest.fixture
def admin(client):
    response = client.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
    assert response.status_code == 200
    return client


@pytest.fixture
def remote(client):
    response = client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert response.status_code == 200
    return client


def test_rejects_anonymous(client):
    assert client.get(DISPLAY_SETTINGS_URL).status_code == 401


def test_returns_only_display_fields_by_default(remote):
    response = remote.get(DISPLAY_SETTINGS_URL)
    assert response.status_code == 200
    assert response.json() == {
        "inter_song_wait_seconds": 5,
        "banner_enabled": True,
        "announcement_display_seconds": 10,
        "announcement_pause_seconds": 20,
        "next_singer_lead_seconds": 30,
        "waiting_screen_enabled": True,
        "autonomous_mode": False,
        "session_code": None,
    }


def test_session_code_is_null_without_open_evening(remote):
    body = remote.get(DISPLAY_SETTINGS_URL).json()
    assert body["session_code"] is None


def test_session_code_reflects_the_open_evening(remote):
    opened = remote.post("/api/remote/evening/open", json={}).json()
    body = remote.get(DISPLAY_SETTINGS_URL).json()
    assert body["session_code"] == opened["session_code"]


def test_autonomous_mode_reflects_admin_updates(admin):
    admin.put(ADMIN_SETTINGS_URL, json={"autonomous_mode": True})
    admin.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    body = admin.get(DISPLAY_SETTINGS_URL).json()
    assert body["autonomous_mode"] is True


def test_reflects_admin_updates(admin):
    admin.put(
        ADMIN_SETTINGS_URL,
        json={"banner_enabled": False, "waiting_screen_enabled": False},
    )
    # Même client, bascule vers le rôle remote (une seule session à la fois,
    # section 10) : c'est ce que verrait l'écran après ce changement.
    response = admin.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert response.status_code == 200

    body = admin.get(DISPLAY_SETTINGS_URL).json()
    assert body["banner_enabled"] is False
    assert body["waiting_screen_enabled"] is False
