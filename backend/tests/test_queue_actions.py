import pytest
from sqlalchemy import select

from app.models import SongPlay
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

QUEUE_URL = "/api/remote/queue"


@pytest.fixture
def evening(client):
    assert client.post("/api/remote/login", json={"password": REMOTE_PASSWORD}).status_code == 200
    client.post("/api/remote/evening/open", json={})
    return client


def add(client, make_track, singer: str) -> dict:
    response = client.post(QUEUE_URL, json={"track_id": make_track().id, "singer_name": singer})
    assert response.status_code == 201
    return response.json()


def queue_ids(client) -> list[int]:
    return [entry["id"] for entry in client.get(QUEUE_URL).json()]


def pin_at(client, entry_id: int, position: int) -> None:
    """Déplacement manuel, comme un glisser-déposer de la télécommande."""
    response = client.put(
        f"{QUEUE_URL}/order",
        json={
            "expected_ids": queue_ids(client),
            "pins": [{"entry_id": entry_id, "position": position}],
        },
    )
    assert response.status_code == 200


def test_wait_requires_a_current_and_a_next_song(evening, make_track):
    assert evening.post(f"{QUEUE_URL}/wait").status_code == 409
    add(evening, make_track, "Kevin")
    evening.post(f"{QUEUE_URL}/advance")
    assert evening.post(f"{QUEUE_URL}/wait").status_code == 409


def test_wait_rejects_anonymous(client):
    assert client.post(f"{QUEUE_URL}/wait").status_code == 401


def test_wait_swaps_current_and_next_and_counts_each_song_once(evening, make_track):
    first = add(evening, make_track, "Kevin")
    second = add(evening, make_track, "Julie")
    third = add(evening, make_track, "Léa")
    evening.post(f"{QUEUE_URL}/advance")

    response = evening.post(f"{QUEUE_URL}/wait")

    assert response.status_code == 200
    assert response.json() == {"track_id": second["track_id"], "queue_entry_id": second["id"]}
    playback = evening.get("/api/playback").json()
    assert (playback["track_id"], playback["playing"]) == (second["track_id"], True)
    queue = evening.get(QUEUE_URL).json()
    assert [entry["id"] for entry in queue] == [first["id"], third["id"]]
    assert queue[0]["pinned"] is True

    # La chanson mise en attente reprend juste après : pas de second passage compté.
    assert evening.post(f"{QUEUE_URL}/advance").json()["queue_entry_id"] == first["id"]
    with evening.app.state.session_factory() as session:
        counted = session.scalars(select(SongPlay.queue_entry_id).order_by(SongPlay.id)).all()
    assert counted == [first["id"], second["id"]]


def test_new_song_resets_vocal_volume(evening, make_track):
    add(evening, make_track, "Kevin")
    add(evening, make_track, "Julie")
    evening.post(f"{QUEUE_URL}/advance")
    with evening.websocket_connect("/api/playback/ws") as websocket:
        websocket.receive_json()
        websocket.send_json({"type": "settings", "vocal_volume": 0.8})
        assert websocket.receive_json()["vocal_volume"] == 0.8

    evening.post(f"{QUEUE_URL}/advance")
    assert evening.get("/api/playback").json()["vocal_volume"] == 0.0


def test_auto_sort_unpins_everything_and_undo_restores(evening, make_track):
    first = add(evening, make_track, "Kevin")
    second = add(evening, make_track, "Julie")
    pin_at(evening, second["id"], 0)
    assert queue_ids(evening) == [second["id"], first["id"]]

    sorted_ = evening.post(f"{QUEUE_URL}/auto-sort").json()
    assert sorted_["previous_pins"] == [{"entry_id": second["id"], "position": 0}]
    assert [entry["id"] for entry in sorted_["queue"]] == [first["id"], second["id"]]
    assert not any(entry["pinned"] for entry in sorted_["queue"])

    pins = sorted_["previous_pins"] + [{"entry_id": 9999, "position": 0}]
    undone = evening.post(f"{QUEUE_URL}/auto-sort/undo", json={"pins": pins})
    assert undone.status_code == 200
    assert [entry["id"] for entry in undone.json()] == [second["id"], first["id"]]


def test_undo_keeps_pins_set_after_the_sort(evening, make_track):
    first = add(evening, make_track, "Kevin")
    second = add(evening, make_track, "Julie")
    pin_at(evening, second["id"], 0)
    previous_pins = evening.post(f"{QUEUE_URL}/auto-sort").json()["previous_pins"]
    # Après le tri, l'animateur épingle la seconde en 1 : l'annulation n'y touche pas.
    pin_at(evening, second["id"], 1)

    undone = evening.post(f"{QUEUE_URL}/auto-sort/undo", json={"pins": previous_pins}).json()

    assert [(entry["id"], entry["pinned"]) for entry in undone] == [
        (first["id"], False),
        (second["id"], True),
    ]


def test_wait_checks_expected_entry_id(evening, make_track):
    first = add(evening, make_track, "Kevin")
    second = add(evening, make_track, "Julie")
    evening.post(f"{QUEUE_URL}/advance")

    stale = evening.post(f"{QUEUE_URL}/wait", json={"expected_entry_id": second["id"]})
    assert stale.status_code == 409
    assert evening.get("/api/playback").json()["track_id"] == first["track_id"]

    response = evening.post(f"{QUEUE_URL}/wait", json={"expected_entry_id": first["id"]})
    assert response.json()["queue_entry_id"] == second["id"]


def test_undo_ignores_entries_that_left_the_queue(evening, make_track):
    first = add(evening, make_track, "Kevin")
    second = add(evening, make_track, "Julie")
    evening.delete(f"{QUEUE_URL}/{second['id']}")
    pins = [{"entry_id": second["id"], "position": 0}]
    undone = evening.post(f"{QUEUE_URL}/auto-sort/undo", json={"pins": pins}).json()
    assert [(entry["id"], entry["pinned"]) for entry in undone] == [(first["id"], False)]


def test_auto_sort_routes_require_open_evening(client):
    client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert client.post(f"{QUEUE_URL}/auto-sort").status_code == 404
    assert client.post(f"{QUEUE_URL}/auto-sort/undo", json={"pins": []}).status_code == 404


def test_auto_sort_on_add_setting(client, evening, make_track):
    from fastapi.testclient import TestClient

    admin = TestClient(client.app)
    admin.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
    assert admin.get("/api/admin/settings").json()["queue_auto_sort_on_add"] is True
    response = admin.put("/api/admin/settings", json={"queue_auto_sort_on_add": False})
    assert response.json()["queue_auto_sort_on_add"] is False

    kevin = add(evening, make_track, "Kevin")
    evening.post(f"{QUEUE_URL}/advance")
    second_kevin = add(evening, make_track, "Kevin")
    # Julie n'a jamais chanté mais arrive en fin de file, réglage désactivé.
    julie = add(evening, make_track, "Julie")
    assert julie["pinned"] is True
    assert queue_ids(evening) == [second_kevin["id"], julie["id"]]
    assert kevin["id"] not in queue_ids(evening)
