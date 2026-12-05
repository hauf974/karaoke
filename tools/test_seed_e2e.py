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
def test_seed_se_connecte_puis_envoie_la_piste(fake_server, tmp_path, monkeypatch, upload_status, expected):
    import requests

    # Durée réduite : le test vérifie l'enchaînement des appels, pas l'audio.
    monkeypatch.setattr(seed_e2e, "LONG_LINES_DURATION", 2.0)
    fake_server.upload_status = upload_status

    result = seed_e2e.seed(
        requests.Session(), f"http://127.0.0.1:{fake_server.server_port}", "fictif", tmp_path
    )

    assert result == expected
    paths = [path for path, _ in fake_server.requests]
    assert paths == ["/api/admin/login", "/api/admin/library/upload"]
    with zipfile.ZipFile(tmp_path / "bundle.zip") as archive:
        lyrics = archive.read("lyrics.lrc").decode()
    assert "anticonstitutionnellementanticonstitutionnellement" in lyrics
    assert f"[ti:{seed_e2e.LONG_LINES_TITLE}]" in lyrics
