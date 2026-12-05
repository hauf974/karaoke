import asyncio
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from starlette.websockets import WebSocketDisconnect

from app.playback import LoadCommand, PlaybackHub, SettingsCommand, quantize_speed
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

URL = "/api/playback/ws"

DEFAULT_STATE = {
    "track_id": None,
    "playing": False,
    "position_seconds": 0.0,
    "vocal_volume": 0.0,
    "semitones": 0,
    "speed": 1.0,
    "audio_effects_enabled": False,
    "revision": 0,
}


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


class TestQuantizeSpeed:
    @pytest.mark.parametrize(
        "value, expected",
        [
            (1.0, 1.0),
            (1.07, 1.05),
            (1.02, 1.0),
            (0.5, 0.7),  # borne basse
            (2.0, 1.3),  # borne haute
            (1.325, 1.3),
        ],
    )
    def test_quantize(self, value, expected):
        assert quantize_speed(value) == expected


def test_load_resets_vocal_volume():
    hub = PlaybackHub(lambda: nullcontext(SimpleNamespace(get=lambda *_: None)))
    asyncio.run(hub.apply_command(SettingsCommand(vocal_volume=0.7, semitones=2), sender=None))
    asyncio.run(hub.apply_command(LoadCommand(track_id=3), sender=None))
    state = hub.snapshot()
    assert (state.track_id, state.vocal_volume, state.semitones) == (3, 0.0, 2)


class TestAuthorisation:
    def test_anonymous_connection_is_refused(self, client):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(URL):
                pass

    def test_admin_connection_is_accepted(self, admin):
        with admin.websocket_connect(URL) as ws:
            assert ws.receive_json()["track_id"] is None

    def test_remote_connection_is_accepted(self, remote):
        with remote.websocket_connect(URL) as ws:
            assert ws.receive_json()["playing"] is False

    def test_rest_endpoint_rejects_anonymous(self, client):
        assert client.get("/api/playback").status_code == 401

    def test_rest_endpoint_accepts_admin(self, admin):
        assert admin.get("/api/playback").status_code == 200


class TestBroadcast:
    def test_initial_snapshot_is_the_default_state(self, admin):
        with admin.websocket_connect(URL) as ws:
            assert ws.receive_json() == DEFAULT_STATE

    def test_command_from_one_connection_reaches_the_other(self, admin):
        with admin.websocket_connect(URL) as sender, admin.websocket_connect(URL) as receiver:
            sender.receive_json()
            receiver.receive_json()

            sender.send_json({"type": "load", "track_id": 7})

            assert sender.receive_json()["track_id"] == 7
            update = receiver.receive_json()
            assert update["track_id"] == 7
            assert update["revision"] == 1

    def test_progress_is_not_echoed_to_its_sender(self, admin):
        with admin.websocket_connect(URL) as sender, admin.websocket_connect(URL) as receiver:
            sender.receive_json()
            receiver.receive_json()

            sender.send_json({"type": "progress", "position_seconds": 12.5})
            assert receiver.receive_json()["position_seconds"] == 12.5

            # Si le progress avait été renvoyé au sender, cette seconde commande
            # recevrait la révision 3 (progress + pause) au lieu de 2.
            sender.send_json({"type": "pause"})
            assert sender.receive_json()["revision"] == 2

    def test_revision_increases_with_each_command(self, admin):
        with admin.websocket_connect(URL) as ws:
            ws.receive_json()
            ws.send_json({"type": "play"})
            assert ws.receive_json()["revision"] == 1
            ws.send_json({"type": "pause"})
            assert ws.receive_json()["revision"] == 2

    def test_out_of_bounds_settings_are_ignored(self, admin):
        with admin.websocket_connect(URL) as ws:
            ws.receive_json()
            ws.send_json({"type": "settings", "semitones": 42})
            # Commande invalide : aucune diffusion. La commande valide suivante
            # repart donc de la révision 0, avec le demi-ton resté à zéro.
            ws.send_json({"type": "play"})
            update = ws.receive_json()
            assert update["revision"] == 1
            assert update["semitones"] == 0

    def test_speed_setting_is_quantized(self, admin):
        with admin.websocket_connect(URL) as ws:
            ws.receive_json()
            ws.send_json({"type": "settings", "speed": 1.07})
            assert ws.receive_json()["speed"] == 1.05


class TestRestEndpoint:
    def test_reflects_audio_effects_setting(self, admin):
        admin.put("/api/admin/settings", json={"audio_effects_enabled": True})
        assert admin.get("/api/playback").json()["audio_effects_enabled"] is True

        admin.put("/api/admin/settings", json={"audio_effects_enabled": False})
        assert admin.get("/api/playback").json()["audio_effects_enabled"] is False
