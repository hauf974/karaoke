import pytest

from tests.conftest import (
    ADMIN_PASSWORD,
    ADMIN_USER,
    REMOTE_PASSWORD,
    REMOTE_USER,
)


@pytest.mark.parametrize(
    "space, user, password",
    [
        ("admin", ADMIN_USER, ADMIN_PASSWORD),
        ("remote", REMOTE_USER, REMOTE_PASSWORD),
    ],
)
class TestEspace:
    def test_me_sans_session(self, client, space, user, password):
        response = client.get(f"/api/{space}/me")
        assert response.status_code == 401

    def test_login_ok_puis_me(self, client, space, user, password):
        response = client.post(
            f"/api/{space}/login",
            json={"username": user, "password": password},
        )
        assert response.status_code == 200
        assert response.json()["user"] == user

        me = client.get(f"/api/{space}/me")
        assert me.status_code == 200
        assert me.json() == {"user": user, "role": space}

    def test_login_mauvais_mdp(self, client, space, user, password):
        response = client.post(
            f"/api/{space}/login",
            json={"username": user, "password": "faux"},
        )
        assert response.status_code == 401
        assert client.get(f"/api/{space}/me").status_code == 401

    def test_login_mauvais_user(self, client, space, user, password):
        response = client.post(
            f"/api/{space}/login",
            json={"username": "inconnu", "password": password},
        )
        assert response.status_code == 401

    def test_logout(self, client, space, user, password):
        client.post(
            f"/api/{space}/login",
            json={"username": user, "password": password},
        )
        assert client.get(f"/api/{space}/me").status_code == 200
        assert client.post(f"/api/{space}/logout").status_code == 200
        assert client.get(f"/api/{space}/me").status_code == 401


def test_cloisonnement_admin_vs_remote(client):
    client.post(
        "/api/admin/login",
        json={"username": ADMIN_USER, "password": ADMIN_PASSWORD},
    )
    assert client.get("/api/admin/me").status_code == 200
    assert client.get("/api/remote/me").status_code == 401
