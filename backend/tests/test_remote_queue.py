import pytest

from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

EVENING_URL = "/api/remote/evening"
QUEUE_URL = "/api/remote/queue"
SINGERS_URL = "/api/remote/singers"


@pytest.fixture
def remote(client):
    response = client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert response.status_code == 200
    return client


@pytest.fixture
def evening(remote):
    remote.post(f"{EVENING_URL}/open", json={})
    return remote


def test_queue_routes_require_open_evening(remote):
    assert remote.get(SINGERS_URL).status_code == 404
    assert remote.get(QUEUE_URL).status_code == 404
    assert remote.post(QUEUE_URL, json={"track_id": 1, "singer_name": "Kevin"}).status_code == 404
    assert remote.get(f"{QUEUE_URL}/next").status_code == 404


def test_actions_reject_anonymous(client):
    assert client.get(SINGERS_URL).status_code == 401
    assert client.get(QUEUE_URL).status_code == 401
    assert client.post(QUEUE_URL, json={"track_id": 1, "singer_name": "Kevin"}).status_code == 401
    assert client.post(f"{QUEUE_URL}/advance").status_code == 401
    assert client.get(f"{QUEUE_URL}/next").status_code == 401


def test_add_to_queue_creates_entry_and_singer(evening, make_track):
    track = make_track()
    response = evening.post(QUEUE_URL, json={"track_id": track.id, "singer_name": "Kevin"})
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "waiting"
    assert body["pinned"] is False
    assert body["singer_name"] == "Kevin"
    assert body["artist"] == track.artist
    assert body["title"] == track.title

    assert evening.get(SINGERS_URL).json() == [{"id": body["singer_id"], "name": "Kevin"}]
    assert len(evening.get(QUEUE_URL).json()) == 1


def test_add_to_queue_strips_singer_name_for_reuse(evening, make_track):
    first = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    second = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "  Kevin  "}
    ).json()
    assert first["singer_id"] == second["singer_id"]


def test_add_to_queue_rejects_duplicate_track(evening, make_track):
    track = make_track()
    evening.post(QUEUE_URL, json={"track_id": track.id, "singer_name": "Kevin"})
    response = evening.post(QUEUE_URL, json={"track_id": track.id, "singer_name": "Julie"})
    assert response.status_code == 409


def test_add_to_queue_rejects_over_the_limit(evening, make_track):
    for _ in range(3):
        response = evening.post(
            QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
        )
        assert response.status_code == 201

    response = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    )
    assert response.status_code == 409
    assert "3 chansons" in response.json()["detail"]


def test_delete_queue_entry_removes_it(evening, make_track):
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    response = evening.delete(f"{QUEUE_URL}/{entry['id']}")
    assert response.status_code == 204
    assert evening.get(QUEUE_URL).json() == []


def test_hold_then_resume(evening, make_track):
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()

    held = evening.post(f"{QUEUE_URL}/{entry['id']}/hold").json()
    assert held["status"] == "on_hold"

    resumed = evening.post(f"{QUEUE_URL}/{entry['id']}/resume").json()
    assert resumed["status"] == "waiting"


def test_postpone_keeps_status_waiting(evening, make_track):
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    response = evening.post(f"{QUEUE_URL}/{entry['id']}/postpone")
    assert response.status_code == 200
    assert response.json()["status"] == "waiting"


def test_report_marks_track_to_check_and_removes_entry(evening, make_track):
    track = make_track()
    entry = evening.post(
        QUEUE_URL, json={"track_id": track.id, "singer_name": "Kevin"}
    ).json()

    response = evening.post(f"{QUEUE_URL}/{entry['id']}/report")
    assert response.status_code == 204
    assert evening.get(QUEUE_URL).json() == []
    assert evening.get(f"/api/library/tracks/{track.id}").json()["status"] == "to_check"


def test_unknown_entry_is_404(evening):
    assert evening.post(f"{QUEUE_URL}/999/hold").status_code == 404


def test_advance_with_empty_queue_sends_stop(evening):
    response = evening.post(f"{QUEUE_URL}/advance")
    assert response.status_code == 200
    assert response.json() == {"track_id": None, "queue_entry_id": None}
    assert evening.get("/api/playback").json()["track_id"] is None


def test_advance_picks_first_waiting_entry(evening, make_track):
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()

    response = evening.post(f"{QUEUE_URL}/advance")
    assert response.status_code == 200
    body = response.json()
    assert body["queue_entry_id"] == entry["id"]
    assert body["track_id"] == entry["track_id"]

    # Bloc E : l'enchaînement démarre lui-même la lecture, que ce soit le
    # bouton manuel de la télécommande ou l'écran qui le déclenche.
    playback = evening.get("/api/playback").json()
    assert playback["track_id"] == entry["track_id"]
    assert playback["playing"] is True

    # L'entrée en cours de lecture ne fait plus partie de la file d'attente
    # affichée (seules waiting et on_hold y figurent).
    assert evening.get(QUEUE_URL).json() == []


def test_advance_respecting_stop_flag_pauses_without_consuming_the_queue(evening, make_track):
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    evening.post(f"{QUEUE_URL}/advance")
    evening.post(f"{EVENING_URL}/stop-after-current", json={"enabled": True})

    response = evening.post(f"{QUEUE_URL}/advance", json={"respect_stop_flag": True})
    assert response.status_code == 200
    assert response.json() == {"track_id": None, "queue_entry_id": None}

    playback = evening.get("/api/playback").json()
    assert playback["track_id"] == entry["track_id"]
    assert playback["playing"] is False

    # Rien n'a été consommé : le drapeau reste posé, l'évènement est repris
    # tel quel par un appui ultérieur sur « Chanson suivante ».
    assert evening.get(EVENING_URL).json()["stop_after_current"] is True


def test_advance_without_respect_stop_flag_ignores_the_flag(evening, make_track):
    first = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    second = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    evening.post(f"{QUEUE_URL}/advance")
    evening.post(f"{EVENING_URL}/stop-after-current", json={"enabled": True})

    response = evening.post(f"{QUEUE_URL}/advance")
    assert response.json()["queue_entry_id"] == second["id"]
    assert evening.get("/api/playback").json()["playing"] is True
    assert evening.get(EVENING_URL).json()["stop_after_current"] is False
    assert first["id"] not in {e["id"] for e in evening.get(QUEUE_URL).json()}


def test_advance_rejects_mismatched_expected_entry_id(evening, make_track):
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    evening.post(f"{QUEUE_URL}/advance")

    response = evening.post(
        f"{QUEUE_URL}/advance", json={"expected_entry_id": entry["id"] + 999}
    )
    assert response.status_code == 409
    # Rien n'a changé : l'entrée promue plus tôt reste en lecture.
    assert evening.get("/api/playback").json()["track_id"] == entry["track_id"]


def test_advance_accepts_matching_expected_entry_id(evening, make_track):
    first = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    second = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    evening.post(f"{QUEUE_URL}/advance")

    response = evening.post(
        f"{QUEUE_URL}/advance", json={"expected_entry_id": first["id"]}
    )
    assert response.status_code == 200
    assert response.json()["queue_entry_id"] == second["id"]


def test_get_queue_next_reflects_pick_next_order(evening, make_track):
    assert evening.get(f"{QUEUE_URL}/next").json() is None

    first = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    evening.post(QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Julie"})

    next_up = evening.get(f"{QUEUE_URL}/next").json()
    assert next_up == {
        "queue_entry_id": first["id"],
        "track_id": first["track_id"],
        "artist": first["artist"],
        "title": first["title"],
        "singer_name": "Kevin",
    }


def test_advance_marks_previous_entry_done_and_frees_the_limit(evening, make_track):
    first = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    second = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()

    evening.post(f"{QUEUE_URL}/advance")
    response = evening.post(f"{QUEUE_URL}/advance")
    assert response.json()["queue_entry_id"] == second["id"]

    queue_ids = {entry["id"] for entry in evening.get(QUEUE_URL).json()}
    assert first["id"] not in queue_ids


def test_current_is_none_until_a_song_plays(evening, make_track):
    assert evening.get(f"{QUEUE_URL}/current").json() is None
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    evening.post(f"{QUEUE_URL}/advance")

    current = evening.get(f"{QUEUE_URL}/current").json()
    assert current["id"] == entry["id"]
    assert current["status"] == "playing"
    assert current["singer_name"] == "Kevin"


def test_current_requires_open_evening_and_remote_role(client):
    assert client.get(f"{QUEUE_URL}/current").status_code == 401
    client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert client.get(f"{QUEUE_URL}/current").status_code == 404


def test_change_singer_reuses_existing_name_or_creates_one(evening, make_track):
    kevin = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    julie = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Julie"}
    ).json()

    response = evening.put(f"{QUEUE_URL}/{kevin['id']}/singer", json={"singer_name": " Julie "})
    assert response.status_code == 200
    assert response.json()["singer_id"] == julie["singer_id"]
    assert response.json()["singer_name"] == "Julie"

    renamed = evening.put(
        f"{QUEUE_URL}/{kevin['id']}/singer", json={"singer_name": "Sophie"}
    ).json()
    assert renamed["singer_name"] == "Sophie"
    names = [singer["name"] for singer in evening.get(SINGERS_URL).json()]
    assert "Sophie" in names


def test_change_singer_rejects_over_the_limit(evening, make_track):
    for _ in range(3):
        evening.post(QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Julie"})
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()

    response = evening.put(f"{QUEUE_URL}/{entry['id']}/singer", json={"singer_name": "Julie"})
    assert response.status_code == 409
    assert response.json()["detail"] == "Ce chanteur a déjà 3 chansons en attente"
    assert evening.get(QUEUE_URL).json()[-1]["singer_name"] == "Kevin"


def test_change_singer_validates_input(evening, make_track):
    entry = evening.post(
        QUEUE_URL, json={"track_id": make_track().id, "singer_name": "Kevin"}
    ).json()
    for blank in ("", "   "):
        response = evening.put(f"{QUEUE_URL}/{entry['id']}/singer", json={"singer_name": blank})
        assert response.status_code == 422
    unknown = evening.put(f"{QUEUE_URL}/9999/singer", json={"singer_name": "Julie"})
    assert unknown.status_code == 404


def test_add_to_queue_rejects_blank_singer_name(evening, make_track):
    response = evening.post(QUEUE_URL, json={"track_id": make_track().id, "singer_name": "   "})
    assert response.status_code == 422
    assert evening.get(SINGERS_URL).json() == []


def test_advance_expecting_idle_refuses_when_a_song_plays(evening, make_track):
    for name in ("Kevin", "Julie"):
        evening.post(QUEUE_URL, json={"track_id": make_track().id, "singer_name": name})

    first = evening.post(f"{QUEUE_URL}/advance", json={"expect_idle": True})
    assert first.status_code == 200
    playing = first.json()["queue_entry_id"]

    refused = evening.post(f"{QUEUE_URL}/advance", json={"expect_idle": True})
    assert refused.status_code == 409
    assert evening.get(f"{QUEUE_URL}/current").json()["id"] == playing


def _titles(entries: list[dict]) -> list[str]:
    return [entry["title"] for entry in entries]


def _add_titles(client, make_track, titles: str) -> list[dict]:
    return [
        client.post(
            QUEUE_URL, json={"track_id": make_track(title=title).id, "singer_name": title}
        ).json()
        for title in titles
    ]


def _order(client, expected: list[dict], pins: list[tuple[dict, int]]):
    """Dépôt tel que l'envoie le front : la file affichée et les épinglages."""
    return client.put(
        f"{QUEUE_URL}/order",
        json={
            "expected_ids": [entry["id"] for entry in expected],
            "pins": [{"entry_id": entry["id"], "position": rank} for entry, rank in pins],
        },
    )


def test_order_renormalizes_stale_pins(client, evening, make_track):
    """Tri à l'ajout désactivé : A à E épinglées de 0 à 4. Après deux chansons
    passées, C, D et E restent épinglées à 2, 3 et 4 alors qu'elles sont
    affichées aux rangs 0, 1 et 2. E déposée sur D doit donner C, E, D."""
    from fastapi.testclient import TestClient

    admin = TestClient(client.app)
    admin.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
    admin.put("/api/admin/settings", json={"queue_auto_sort_on_add": False})
    _, _, c, d, e = _add_titles(evening, make_track, "ABCDE")
    evening.post(f"{QUEUE_URL}/advance")
    evening.post(f"{QUEUE_URL}/advance")
    assert _titles(evening.get(QUEUE_URL).json()) == ["C", "D", "E"]

    response = _order(evening, [c, d, e], [(c, 0), (e, 1), (d, 2)])
    assert response.status_code == 200
    assert _titles(response.json()) == ["C", "E", "D"]
    assert _titles(evening.get(QUEUE_URL).json()) == ["C", "E", "D"]

    # Un nouveau déplacement part des rangs affichés : D remonte en tête.
    response = _order(evening, [c, e, d], [(d, 0), (c, 1), (e, 2)])
    assert _titles(response.json()) == ["D", "C", "E"]


def test_order_keeps_unpinned_entries_floating(evening, make_track):
    a, b, c = _add_titles(evening, make_track, "ABC")
    body = _order(evening, [a, b, c], [(c, 0)]).json()
    assert [(entry["title"], entry["pinned"]) for entry in body] == [
        ("C", True),
        ("A", False),
        ("B", False),
    ]


def test_order_refuses_when_an_entry_left_the_queue(evening, make_track):
    a, b = _add_titles(evening, make_track, "AB")
    evening.delete(f"{QUEUE_URL}/{a['id']}")
    assert _order(evening, [a, b], [(b, 0)]).status_code == 409
    assert [entry["pinned"] for entry in evening.get(QUEUE_URL).json()] == [False]


def test_order_refuses_when_the_unpinned_head_started_playing(evening, make_track):
    # L'écran a enchaîné : A, tête non épinglée, est passée en lecture.
    a, b, c = _add_titles(evening, make_track, "ABC")
    evening.post(f"{QUEUE_URL}/advance")
    response = _order(evening, [a, b, c], [(c, 1)])
    assert response.status_code == 409
    assert response.json()["detail"] == "La file a changé entre-temps"
    assert [entry["pinned"] for entry in evening.get(QUEUE_URL).json()] == [False, False]


def test_order_refuses_after_wait_from_another_device(evening, make_track):
    _, b, c = _add_titles(evening, make_track, "ABC")
    evening.post(f"{QUEUE_URL}/advance")
    # Affiché : B, C. Un autre appareil fait « Attendre » : B joue, A revient.
    evening.post(f"{QUEUE_URL}/wait")
    assert _titles(evening.get(QUEUE_URL).json()) == ["A", "C"]
    assert _order(evening, [b, c], [(c, 0)]).status_code == 409
    assert _titles(evening.get(QUEUE_URL).json()) == ["A", "C"]


def test_order_rejects_duplicates_and_pins_outside_the_display(evening, make_track):
    a, b = _add_titles(evening, make_track, "AB")
    assert _order(evening, [a, b], [(a, 0), (a, 1)]).status_code == 422
    assert _order(evening, [a, b], [(a, 0), (b, 0)]).status_code == 422
    assert _order(evening, [a, a], [(a, 0)]).status_code == 422
    assert _order(evening, [a], [(b, 0)]).status_code == 422
    assert _order(evening, [a, b], [(a, 2)]).status_code == 422


def test_order_requires_open_evening(remote):
    response = remote.put(f"{QUEUE_URL}/order", json={"expected_ids": [], "pins": []})
    assert response.status_code == 404
