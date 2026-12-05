import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import seed_e2e  # noqa: E402
from test_make_demo_track import requires_ffmpeg  # noqa: E402


def test_paroles_de_recette_tres_longues_avec_un_mot_insecable():
    texts = [text for _, text in seed_e2e.LONG_LINES_LYRICS]
    assert len(texts) == 3  # précédente, en cours, suivante affichées ensemble
    assert all(len(text) > 120 for text in texts)
    assert any(len(word) > 40 for text in texts for word in text.split())
    # Les trois lignes restent affichées assez longtemps pour toute la recette.
    times = [time for time, _ in seed_e2e.LONG_LINES_LYRICS]
    assert times[2] - times[1] >= 120
    assert seed_e2e.LONG_LINES_DURATION > times[2]


class _RecordingHandler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.requests.append((self.path, body))  # type: ignore[attr-defined]
        if self.path == "/api/admin/login":
            self._reply(200, b'{"role": "admin"}')
        elif self.path == "/api/admin/library/upload":
            status = self.server.upload_status  # type: ignore[attr-defined]
            self._reply(status, b'{"id": 7, "status": "ready"}' if status == 201 else b"")
        else:
            self._reply(404, b"")

    def _reply(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def fake_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _RecordingHandler)
    server.requests = []  # type: ignore[attr-defined]
    server.upload_status = 201  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    thread.join()


@requires_ffmpeg
@pytest.mark.parametrize("upload_status, expected", [(201, {"id": 7, "status": "ready"}), (409, None)])
def test_seed_se_connecte_puis_envoie_les_pistes(fake_server, tmp_path, monkeypatch, upload_status, expected):
    import requests

    # Durées réduites : le test vérifie l'enchaînement des appels, pas l'audio.
    monkeypatch.setattr(seed_e2e, "LONG_LINES_DURATION", 2.0)
    monkeypatch.setattr(seed_e2e, "CATALOG_DURATION", 2.0)
    fake_server.upload_status = upload_status

    result = seed_e2e.seed(
        requests.Session(), f"http://127.0.0.1:{fake_server.server_port}", "fictif", tmp_path
    )

    total = 1 + len(seed_e2e.CATALOG)
    assert result == [expected] * total
    paths = [path for path, _ in fake_server.requests]
    assert paths == ["/api/admin/login"] + ["/api/admin/library/upload"] * total
    with zipfile.ZipFile(tmp_path / "bundle.zip") as archive:
        lyrics = archive.read("lyrics.lrc").decode()
    assert "anticonstitutionnellementanticonstitutionnellement" in lyrics
    assert f"[ti:{seed_e2e.LONG_LINES_TITLE}]" in lyrics
    with zipfile.ZipFile(tmp_path / "catalog-0.zip") as archive:
        assert sorted(archive.namelist()) == [
            "instrumental.opus",
            "lyrics.lrc",
            "metadata.json",
            "vocal.opus",
        ]
        assert "[ti:Je l'aime à mourir]" in archive.read("lyrics.lrc").decode()


def test_catalogue_de_recherche_de_la_telecommande():
    names = [(artist, title) for artist, title, _ in seed_e2e.CATALOG]
    assert ("Francis Cabrel", "Je l'aime à mourir") in names
    assert len(set(names)) == len(names)  # un doublon serait refusé (409)
    # « mourir » : des titres et un artiste.
    assert sum("mourir" in title.lower() for _, title in names) >= 2
    assert any("mourir" in artist.lower() for artist, _ in names)
    # Le mot réservé aux paroles n'apparaît dans aucun titre ni artiste.
    word = seed_e2e.LYRICS_ONLY_WORD
    assert not any(word in f"{artist} {title}".lower() for artist, title in names)
    assert any(word in text for _, _, lines in seed_e2e.CATALOG for _, text in lines)
    # Assez de pistes d'un même artiste pour remplir et faire défiler un onglet.
    assert sum(artist == seed_e2e.LIST_ARTIST for artist, _ in names) >= 20
