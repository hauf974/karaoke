"""Parcours complet du mode autonome (jalon 5), de bout en bout.

Deux appareils rejoignent la même soirée, ajoutent des titres, et la rotation
équitable (section 3) est vérifiée depuis la télécommande, pas seulement
depuis les fonctions unitaires de `queue.py`. Un titre absent de la
bibliothèque donne une demande visible côté administration. La clôture de la
soirée impose une réinscription, conformément à la décision du jalon 5
(cookie d'appareil lié à la soirée seule).
"""

from fastapi.testclient import TestClient

from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

CLIENT_URL = "/api/client"
EVENING_URL = "/api/remote/evening"
ADMIN_SETTINGS_URL = "/api/admin/settings"


def login(app, path: str, password: str) -> TestClient:
    device = TestClient(app)
    response = device.post(path, json={"password": password})
    assert response.status_code == 200
    return device


def join(device: TestClient, code: str, name: str):
    response = device.post(f"{CLIENT_URL}/join", json={"code": code, "name": name})
    assert response.status_code == 201, response.text
    return response.json()


def test_full_client_journey(client, make_track):
    admin = login(client.app, "/api/admin/login", ADMIN_PASSWORD)
    remote = login(client.app, "/api/remote/login", REMOTE_PASSWORD)

    admin.put(ADMIN_SETTINGS_URL, json={"autonomous_mode": True})
    evening = remote.post(f"{EVENING_URL}/open", json={}).json()
    code = evening["session_code"]

    alice = TestClient(client.app)
    bob = TestClient(client.app)
    join(alice, code, "Alice")
    join(bob, code, "Bob")

    track_alice_1 = make_track(artist="A", title="Un")
    track_bob_1 = make_track(artist="B", title="Un")
    track_alice_2 = make_track(artist="A", title="Deux")

    assert alice.post(f"{CLIENT_URL}/queue", json={"track_id": track_alice_1.id}).status_code == 201
    assert bob.post(f"{CLIENT_URL}/queue", json={"track_id": track_bob_1.id}).status_code == 201
    assert alice.post(f"{CLIENT_URL}/queue", json={"track_id": track_alice_2.id}).status_code == 201

    # Personne n'a encore chanté : premier arrivé, premier servi.
    queue = remote.get("/api/remote/queue").json()
    assert [entry["singer_name"] for entry in queue] == ["Alice", "Bob", "Alice"]

    # Premier enchaînement : rien ne jouait encore, la chanson d'Alice démarre.
    assert remote.post("/api/remote/queue/advance", json={"respect_stop_flag": False}).status_code == 200
    queue = remote.get("/api/remote/queue").json()
    assert [entry["singer_name"] for entry in queue] == ["Bob", "Alice"]

    # Deuxième enchaînement : la chanson d'Alice se termine (elle a chanté une
    # fois). Bob, qui n'a jamais chanté, passe avant le deuxième titre d'Alice,
    # même si celui-ci est dans la file depuis plus longtemps.
    assert remote.post("/api/remote/queue/advance", json={"respect_stop_flag": False}).status_code == 200
    queue = remote.get("/api/remote/queue").json()
    assert [entry["singer_name"] for entry in queue] == ["Alice"]

    # Un titre absent de la bibliothèque crée une demande visible de
    # l'administration, sous le canal client (section 5).
    request = alice.post(
        f"{CLIENT_URL}/requests", json={"artist": "Kevin MacLeod", "title": "Impact Moderato"}
    )
    assert request.status_code == 201
    imports = admin.get("/api/admin/imports").json()
    matching = [job for job in imports if job["id"] == request.json()["id"]]
    assert len(matching) == 1
    assert matching[0]["channel"] == "client"
    assert matching[0]["status"] == "pending"

    # Clôture de la soirée : le cookie d'appareil ne vaut plus (section 4,
    # décision du jalon 5 — lié à la soirée seule), réinscription obligatoire.
    remote.post(f"{EVENING_URL}/close")
    state = alice.get(f"{CLIENT_URL}/state").json()
    assert state["evening_open"] is False
    assert state["registered"] is False
    assert alice.get(f"{CLIENT_URL}/mine").status_code == 404

    new_evening = remote.post(f"{EVENING_URL}/open", json={}).json()
    rejoin = join(alice, new_evening["session_code"], "Alice")
    assert rejoin["registered"] is True

    # Aucune chanson en attente héritée de la soirée précédente (la file est
    # scindée par soirée), mais la demande encore en attente de traitement
    # reste suivie : elle ne dépend pas d'une soirée précise (simplification
    # assumée, voir CLAUDE.md).
    mine = alice.get(f"{CLIENT_URL}/mine").json()
    assert mine["queue"] == []
    assert [request["title"] for request in mine["requests"]] == ["Impact Moderato"]
