import pytest
import requests

from worker.pipeline.lyrics import fetch_lyrics

LRC = "[00:01.00] Première ligne\n[00:04.50] Deuxième ligne"


def fetch(httpserver, tmp_path, duration=181.4):
    return fetch_lyrics("Artiste", "Titre", duration, tmp_path, base_url=httpserver.url_for(""))


def test_synced_lyrics_are_written_as_lrc(httpserver, tmp_path):
    httpserver.expect_request(
        "/api/get",
        query_string={"artist_name": "Artiste", "track_name": "Titre", "duration": "181"},
    ).respond_with_json({"syncedLyrics": LRC, "plainLyrics": "Première ligne\nDeuxième ligne"})

    result = fetch(httpserver, tmp_path)

    assert result.synced is True
    assert result.path == tmp_path / "lyrics.lrc"
    assert result.path.read_text(encoding="utf-8").strip() == LRC


def test_plain_lyrics_only_are_written_as_txt(httpserver, tmp_path):
    httpserver.expect_request("/api/get").respond_with_json(
        {"syncedLyrics": None, "plainLyrics": "Juste du texte"}
    )

    result = fetch(httpserver, tmp_path)

    assert result.synced is False
    assert result.path == tmp_path / "lyrics.txt"
    assert not (tmp_path / "lyrics.lrc").exists()


def test_unknown_track_gives_no_lyrics(httpserver, tmp_path):
    httpserver.expect_request("/api/get").respond_with_json(
        {"code": 404, "name": "TrackNotFound"}, status=404
    )

    result = fetch(httpserver, tmp_path)

    assert result.path is None and result.synced is False
    assert list(tmp_path.iterdir()) == []


def test_instrumental_track_gives_no_lyrics(httpserver, tmp_path):
    httpserver.expect_request("/api/get").respond_with_json(
        {"instrumental": True, "syncedLyrics": None, "plainLyrics": None}
    )
    assert fetch(httpserver, tmp_path).path is None


def test_empty_lyrics_give_no_lyrics(httpserver, tmp_path):
    httpserver.expect_request("/api/get").respond_with_json(
        {"syncedLyrics": "  ", "plainLyrics": ""}
    )
    assert fetch(httpserver, tmp_path).path is None


@pytest.mark.parametrize("status", [429, 500, 503])
def test_server_errors_do_not_raise(httpserver, tmp_path, status):
    httpserver.expect_request("/api/get").respond_with_data("panne", status=status)
    assert fetch(httpserver, tmp_path).path is None


def test_invalid_json_does_not_raise(httpserver, tmp_path):
    httpserver.expect_request("/api/get").respond_with_data("pas du json")
    assert fetch(httpserver, tmp_path).path is None


def test_unreachable_server_does_not_raise(tmp_path):
    result = fetch_lyrics("A", "T", 100, tmp_path, base_url="http://127.0.0.1:1")
    assert result.path is None


def test_duration_is_optional(httpserver, tmp_path):
    httpserver.expect_request(
        "/api/get", query_string={"artist_name": "Artiste", "track_name": "Titre"}
    ).respond_with_json({"syncedLyrics": LRC})

    assert fetch(httpserver, tmp_path, duration=None).synced is True


def test_user_agent_identifies_the_application(httpserver, tmp_path):
    httpserver.expect_request("/api/get").respond_with_json({})
    fetch(httpserver, tmp_path)
    assert "karaoke-ltn" in httpserver.log[0][0].headers["User-Agent"]
