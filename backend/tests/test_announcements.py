from datetime import timedelta

import pytest

from app.models.base import utcnow
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

ADMIN_URL = "/api/admin/announcements"
REMOTE_URL = "/api/remote/announcements"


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


def test_routes_reject_anonymous(client):
    assert client.get(ADMIN_URL).status_code == 401
    assert client.post(ADMIN_URL, json={"text": "Bonsoir !"}).status_code == 401
    assert client.get(REMOTE_URL).status_code == 401


def test_routes_reject_remote_session(remote):
    assert remote.get(ADMIN_URL).status_code == 401
    assert remote.post(ADMIN_URL, json={"text": "Bonsoir !"}).status_code == 401


def test_create_then_list(admin):
    response = admin.post(ADMIN_URL, json={"text": "Bonne soirée à tous !"})
    assert response.status_code == 201
    body = response.json()
    assert body["text"] == "Bonne soirée à tous !"
    assert body["active"] is True
    assert body["starts_at"] is None
    assert body["ends_at"] is None

    assert [a["id"] for a in admin.get(ADMIN_URL).json()] == [body["id"]]


def test_text_over_120_characters_is_rejected(admin):
    response = admin.post(ADMIN_URL, json={"text": "x" * 121})
    assert response.status_code == 422


def test_empty_text_is_rejected(admin):
    response = admin.post(ADMIN_URL, json={"text": "   "})
    assert response.status_code == 422


def test_update_text_and_active(admin):
    created = admin.post(ADMIN_URL, json={"text": "Annonce initiale"}).json()

    response = admin.put(
        f"{ADMIN_URL}/{created['id']}", json={"text": "Annonce modifiée", "active": False}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["text"] == "Annonce modifiée"
    assert body["active"] is False


def test_update_can_clear_a_planned_date(admin):
    now = utcnow()
    created = admin.post(
        ADMIN_URL,
        json={"text": "Annonce planifiée", "starts_at": now.isoformat()},
    ).json()
    assert created["starts_at"] is not None

    response = admin.put(f"{ADMIN_URL}/{created['id']}", json={"starts_at": None})
    assert response.status_code == 200
    assert response.json()["starts_at"] is None


def test_update_unknown_is_404(admin):
    assert admin.put(f"{ADMIN_URL}/999", json={"text": "x"}).status_code == 404


def test_delete_removes_it(admin):
    created = admin.post(ADMIN_URL, json={"text": "À supprimer"}).json()
    response = admin.delete(f"{ADMIN_URL}/{created['id']}")
    assert response.status_code == 204
    assert admin.get(ADMIN_URL).json() == []


def test_delete_unknown_is_404(admin):
    assert admin.delete(f"{ADMIN_URL}/999").status_code == 404


def _as_remote(client):
    """Bascule le même client vers le rôle remote (une seule session à la
    fois, section 10) : les scénarios ci-dessous créent une annonce côté
    administration puis vérifient ce que l'écran en voit."""
    response = client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert response.status_code == 200
    return client


class TestRemoteAnnouncements:
    def test_inactive_is_excluded(self, admin):
        admin.post(ADMIN_URL, json={"text": "Inactive", "active": False})
        remote = _as_remote(admin)
        assert remote.get(REMOTE_URL).json() == []

    def test_without_dates_is_always_included(self, admin):
        created = admin.post(ADMIN_URL, json={"text": "Permanente"}).json()
        remote = _as_remote(admin)
        assert [a["id"] for a in remote.get(REMOTE_URL).json()] == [created["id"]]

    def test_before_starts_at_is_excluded(self, admin):
        future = utcnow() + timedelta(hours=1)
        admin.post(
            ADMIN_URL, json={"text": "Pas encore", "starts_at": future.isoformat()}
        )
        remote = _as_remote(admin)
        assert remote.get(REMOTE_URL).json() == []

    def test_within_window_is_included(self, admin):
        past = utcnow() - timedelta(hours=1)
        future = utcnow() + timedelta(hours=1)
        created = admin.post(
            ADMIN_URL,
            json={
                "text": "En cours",
                "starts_at": past.isoformat(),
                "ends_at": future.isoformat(),
            },
        ).json()
        remote = _as_remote(admin)
        assert [a["id"] for a in remote.get(REMOTE_URL).json()] == [created["id"]]

    def test_after_ends_at_is_excluded(self, admin):
        past = utcnow() - timedelta(hours=1)
        admin.post(ADMIN_URL, json={"text": "Terminée", "ends_at": past.isoformat()})
        remote = _as_remote(admin)
        assert remote.get(REMOTE_URL).json() == []

    def test_public_shape_hides_management_fields(self, admin):
        admin.post(ADMIN_URL, json={"text": "Visible"})
        remote = _as_remote(admin)
        body = remote.get(REMOTE_URL).json()
        assert body == [{"id": body[0]["id"], "text": "Visible"}]
