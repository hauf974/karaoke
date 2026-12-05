"""Bloc G (jalon 4) : scénario complet par les routes HTTP, comme le reste de
la suite (pas de faux hub, pas de mock). Couvre en un seul déroulé réaliste
ce que les tests unitaires vérifient séparément : ouverture, plusieurs
chanteurs, égalité dans le tri équitable, déplacement manuel épinglé, report
d'une piste défectueuse, mise en attente puis reprise, report (chanteur
absent), arrêt différé, doublon refusé, clôture. La reprise après redémarrage
fait l'objet d'un second test, plus bas.
"""

from tests.conftest import REMOTE_PASSWORD

EVENING_URL = "/api/remote/evening"
QUEUE_URL = "/api/remote/queue"


def _open_evening(client):
    response = client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert response.status_code == 200
    response = client.post(f"{EVENING_URL}/open", json={})
    assert response.status_code == 201
    return client


def _add(client, track, singer_name):
    response = client.post(
        QUEUE_URL, json={"track_id": track.id, "singer_name": singer_name}
    )
    assert response.status_code == 201, response.text
    return response.json()


def _queue_singers(client):
    return [entry["singer_name"] for entry in client.get(QUEUE_URL).json()]


def _advance(client, **payload):
    response = client.post(f"{QUEUE_URL}/advance", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_full_evening_scenario(client, make_track):
    evening = _open_evening(client)

    t1 = make_track("Artiste A", "Titre 1")
    t2 = make_track("Artiste B", "Titre 2")
    t3 = make_track("Artiste C", "Titre 3")
    t4 = make_track("Artiste D", "Titre 4")

    kevin = _add(evening, t1, "Kevin")
    _add(evening, t2, "Julie")
    marc = _add(evening, t3, "Marc")
    dana = _add(evening, t4, "Dana")

    # Personne n'a encore chanté : égalité à zéro, départage par ancienneté
    # d'attente, dans l'ordre d'arrivée (section 3).
    assert _queue_singers(evening) == ["Kevin", "Julie", "Marc", "Dana"]

    # Déplacement manuel (section 3) : Dana passe devant, puis repart à sa
    # place automatique une fois l'épingle retirée par « Trier
    # automatiquement ». Le tri ne réévalue que
    # cette entrée, jamais le reste de la file.
    displayed = [entry["id"] for entry in evening.get(QUEUE_URL).json()]
    moved = evening.put(
        f"{QUEUE_URL}/order",
        json={"expected_ids": displayed, "pins": [{"entry_id": dana["id"], "position": 0}]},
    )
    assert moved.status_code == 200
    assert _queue_singers(evening) == ["Dana", "Kevin", "Julie", "Marc"]
    evening.post(f"{QUEUE_URL}/auto-sort")
    assert _queue_singers(evening) == ["Kevin", "Julie", "Marc", "Dana"]

    # Personne ne joue encore : l'enchaînement choisit la tête de file.
    body = _advance(evening)
    assert body["track_id"] == t1.id
    assert evening.get("/api/playback").json()["playing"] is True
    assert _queue_singers(evening) == ["Julie", "Marc", "Dana"]

    # Signalement d'une chanson défectueuse (section 8) pendant qu'elle joue :
    # retirée de la file, piste à vérifier. Ni chantée ni remise en attente.
    response = evening.post(f"{QUEUE_URL}/{kevin['id']}/report")
    assert response.status_code == 204
    assert evening.get(f"/api/library/tracks/{t1.id}").json()["status"] == "to_check"

    # Rien n'était « en cours » du point de vue de la file (l'entrée signalée
    # a été retirée) : l'enchaînement suivant prend directement la tête.
    body = _advance(evening)
    assert body["track_id"] == t2.id  # Julie
    assert _queue_singers(evening) == ["Marc", "Dana"]

    # Marc absent à son tour (section 3) : reporté, repart plus loin dans la
    # rotation (son ancienneté d'attente est renouvelée), mais reste éligible.
    response = evening.post(f"{QUEUE_URL}/{marc['id']}/postpone")
    assert response.status_code == 200
    assert response.json()["status"] == "waiting"
    assert _queue_singers(evening) == ["Dana", "Marc"]

    # Julie chantée : Dana et Marc sont maintenant à égalité (zéro chanson
    # chacun), Dana passe devant grâce à son ancienneté d'attente plus grande.
    body = _advance(evening)
    assert body["track_id"] == t4.id  # Dana
    assert _queue_singers(evening) == ["Marc"]

    # Marc momentanément indisponible : mis en attente, n'est plus éligible
    # tant qu'il n'a pas repris, mais compte toujours dans sa limite.
    response = evening.post(f"{QUEUE_URL}/{marc['id']}/hold")
    assert response.status_code == 200
    assert response.json()["status"] == "on_hold"

    # Plus personne d'éligible (Marc est en attente, pas prêt) : l'écran
    # repasse en file vide plutôt que de charger n'importe quoi.
    body = _advance(evening)
    assert body == {"track_id": None, "queue_entry_id": None}
    assert evening.get("/api/playback").json()["track_id"] is None

    response = evening.post(f"{QUEUE_URL}/{marc['id']}/resume")
    assert response.status_code == 200
    assert response.json()["status"] == "waiting"

    body = _advance(evening)
    assert body["track_id"] == t3.id  # Marc

    # Arrêt à la fin de la chanson en cours (section 8) : un enchaînement qui
    # respecte le drapeau se met en pause sans rien consommer dans la file.
    evening.post(f"{EVENING_URL}/stop-after-current", json={"enabled": True})
    body = _advance(evening, respect_stop_flag=True)
    assert body == {"track_id": None, "queue_entry_id": None}
    playback = evening.get("/api/playback").json()
    assert playback["track_id"] == t3.id
    assert playback["playing"] is False
    assert evening.get(EVENING_URL).json()["stop_after_current"] is True

    # Le bouton « Chanson suivante » de l'animateur ignore toujours le
    # drapeau : Marc est marqué chanté, la file est désormais vide.
    body = _advance(evening)
    assert body == {"track_id": None, "queue_entry_id": None}
    assert evening.get(EVENING_URL).json()["stop_after_current"] is False

    # Doublon refusé : Marc a déjà chanté ce titre ce soir (section 3), quel
    # que soit le chanteur qui le redemande.
    response = evening.post(QUEUE_URL, json={"track_id": t3.id, "singer_name": "Zoé"})
    assert response.status_code == 409

    response = evening.post(f"{EVENING_URL}/close")
    assert response.status_code == 200
    assert response.json()["session_code"]
    # Plus aucune soirée ouverte : les routes qui en dépendent redeviennent 404.
    assert evening.get(EVENING_URL).status_code == 404
    assert evening.get(QUEUE_URL).status_code == 404


def test_restart_recovers_interrupted_song_at_queue_head(client, make_track):
    evening = _open_evening(client)
    interrupted_track = make_track("Artiste E", "Interrompue")
    waiting_track = make_track("Artiste F", "En attente")

    interrupted = _add(evening, interrupted_track, "Kevin")
    _advance(evening)  # Kevin passe en lecture.
    waiting = _add(evening, waiting_track, "Julie")

    assert evening.get(QUEUE_URL).json() == [
        {
            "id": waiting["id"],
            "status": "waiting",
            "pinned": False,
            "requested_at": waiting["requested_at"],
            "singer_id": waiting["singer_id"],
            "singer_name": "Julie",
            "track_id": waiting_track.id,
            "artist": "Artiste F",
            "title": "En attente",
            "duration_seconds": waiting_track.duration_seconds,
        }
    ]

    # Simule un redémarrage du serveur (section 12) : la chanson interrompue
    # repasse en tête de file, sans tenter de reprendre à la position exacte.
    from app.evening_service import recover_interrupted_songs

    with evening.app.state.session_factory() as session:
        recovered = recover_interrupted_songs(session)
    assert recovered == 1

    queue = evening.get(QUEUE_URL).json()
    assert [entry["id"] for entry in queue] == [interrupted["id"], waiting["id"]]
    assert queue[0]["status"] == "waiting"
    assert queue[0]["pinned"] is True

    # La file reste utilisable normalement après la reprise.
    body = _advance(evening)
    assert body["track_id"] == interrupted_track.id
