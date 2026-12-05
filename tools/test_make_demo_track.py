import json
import subprocess
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import make_demo_track as demo  # noqa: E402

from app.bundle import check_audio, extract_bundle  # noqa: E402


def _ffmpeg_available() -> bool:
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False
    return True


requires_ffmpeg = pytest.mark.skipif(not _ffmpeg_available(), reason="ffmpeg absent de l'environnement")


def test_format_lrc_timestamp():
    assert demo.format_lrc_timestamp(0.0) == "[00:00.00]"
    assert demo.format_lrc_timestamp(65.5) == "[01:05.50]"
    assert demo.format_lrc_timestamp(9.004) == "[00:09.00]"


def test_build_lyrics_contient_les_cas_penibles():
    lines = demo.build_lyrics("Artiste", "Titre").splitlines()
    assert "[ar:Artiste]" in lines
    assert "[ti:Titre]" in lines
    assert "[00:12.00]" in lines  # ligne vide : silence pendant le grand intervalle
    assert any(len(line) > 150 for line in lines)  # ligne très longue
    assert "[00:27.00]Si la fin approche" in lines

    times = [time for time, _ in demo.LYRICS_LINES]
    assert max(b - a for a, b in zip(times, times[1:])) >= 10.0  # grand intervalle
    assert demo.TRACK_DURATION - times[-1] >= 10.0  # silence après la dernière ligne


def test_build_metadata():
    payload = json.loads(demo.build_metadata("Artiste", "Titre", 12.5))
    assert payload == {
        "artist": "Artiste",
        "title": "Titre",
        "duration_seconds": 12.5,
        "source": "local_bundle",
    }


def test_build_bundle_contient_les_quatre_fichiers(tmp_path):
    vocal = tmp_path / "v.opus"
    vocal.write_bytes(b"vocal")
    instrumental = tmp_path / "i.opus"
    instrumental.write_bytes(b"instrumental")
    destination = tmp_path / "bundle.zip"

    demo.build_bundle(
        destination,
        vocal=vocal,
        instrumental=instrumental,
        lyrics="[00:00.00]x\n",
        metadata='{"a": 1}',
    )

    with zipfile.ZipFile(destination) as archive:
        assert set(archive.namelist()) == {
            "vocal.opus", "instrumental.opus", "lyrics.lrc", "metadata.json",
        }
        assert archive.read("vocal.opus") == b"vocal"
        assert archive.read("metadata.json") == b'{"a": 1}'


@requires_ffmpeg
def test_make_demo_bundle_est_accepte_par_la_validation_du_serveur(tmp_path):
    destination = tmp_path / "bundle.zip"
    demo.make_demo_bundle(destination, artist="Artiste de test", title="Titre de test", duration=3.0)

    extracted = tmp_path / "extracted"
    with destination.open("rb") as handle:
        metadata, has_lyrics = extract_bundle(handle, extracted)

    assert has_lyrics
    assert metadata.artist == "Artiste de test"
    assert metadata.title == "Titre de test"

    measured_duration = check_audio(extracted, metadata)
    assert abs(measured_duration - 3.0) < 2.0


class _FakeHandler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        state = self.server.state  # type: ignore[attr-defined]
        if self.path == "/api/admin/login":
            if state["password_ok"]:
                self._reply(200, b'{"role": "admin"}')
            else:
                self._reply(401, b"")
            return
        if self.path == "/api/admin/library/upload":
            status = state["upload_status"]
            body = b'{"id": 1, "status": "ready"}' if status == 201 else b""
            self._reply(status, body)
            return
        self._reply(404, b"")

    def _reply(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if body:
            self.wfile.write(body)


def _start_fake_server(*, password_ok: bool, upload_status: int):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakeHandler)
    server.state = {"password_ok": password_ok, "upload_status": upload_status}  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_login_refuse_un_mauvais_mot_de_passe():
    import requests

    server, thread = _start_fake_server(password_ok=False, upload_status=201)
    try:
        with pytest.raises(demo.ServerRefused):
            demo.login(requests.Session(), f"http://127.0.0.1:{server.server_port}", "mauvais")
    finally:
        server.shutdown()
        thread.join()


def test_upload_renvoie_none_sur_conflit(tmp_path):
    import requests

    bundle = tmp_path / "b.zip"
    bundle.write_bytes(b"zip")
    server, thread = _start_fake_server(password_ok=True, upload_status=409)
    try:
        result = demo.upload_bundle(requests.Session(), f"http://127.0.0.1:{server.server_port}", bundle)
        assert result is None
    finally:
        server.shutdown()
        thread.join()


def test_upload_renvoie_la_piste_sur_succes(tmp_path):
    import requests

    bundle = tmp_path / "b.zip"
    bundle.write_bytes(b"zip")
    server, thread = _start_fake_server(password_ok=True, upload_status=201)
    try:
        result = demo.upload_bundle(requests.Session(), f"http://127.0.0.1:{server.server_port}", bundle)
        assert result == {"id": 1, "status": "ready"}
    finally:
        server.shutdown()
        thread.join()


@requires_ffmpeg
def test_make_demo_bundle_accepte_des_paroles_choisies(tmp_path):
    destination = tmp_path / "bundle.zip"
    demo.make_demo_bundle(destination, duration=2.0, lyrics_lines=((0.5, "Une seule ligne"),))

    with zipfile.ZipFile(destination) as archive:
        lyrics = archive.read("lyrics.lrc").decode()
    assert "[00:00.50]Une seule ligne" in lyrics
    assert "Do ré mi fa sol" not in lyrics
