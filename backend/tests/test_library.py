import json

import pytest
from sqlalchemy import text

from app.db import apply_schema_migrations
from app.lyrics import lyrics_fingerprint
from app.models import TrackStatus
from app.models.tracks import fold
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD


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


class TestFold:
    @pytest.mark.parametrize(
        "value, expected",
        [
            ("Édith Piaf", "edith piaf"),
            ("BOHÈME", "boheme"),
            ("  Deux   espaces  ", "deux espaces"),
            ("L'Important c'est la rose", "l important c est la rose"),
            ("Je l’aime à mourir", "je l aime a mourir"),
            ("Cœur de pirate", "coeur de pirate"),
            ("Ægir", "aegir"),
            ("Straße", "strasse"),
            ("AC/DC", "ac dc"),
            ("La Vie en rose (Live)", "la vie en rose live"),
            ("", ""),
            ("   ", ""),
        ],
    )
    def test_fold(self, value, expected):
        assert fold(value) == expected


class TestSearchAuthorisation:
    def test_anonymous_is_rejected(self, client):
        assert client.get("/api/library/tracks").status_code == 401

    def test_admin_is_accepted(self, admin):
        assert admin.get("/api/library/tracks").status_code == 200

    def test_remote_is_accepted(self, remote):
        assert remote.get("/api/library/tracks").status_code == 200


class TestSearch:
    def test_accent_and_case_insensitive(self, admin, make_track):
        make_track("Édith Piaf", "La Vie en Rose")
        assert admin.get("/api/library/tracks", params={"q": "boheme"}).json() == []

        results = admin.get("/api/library/tracks", params={"q": "edith"}).json()
        assert [r["artist"] for r in results] == ["Édith Piaf"]

        results = admin.get("/api/library/tracks", params={"q": "PIAF"}).json()
        assert [r["artist"] for r in results] == ["Édith Piaf"]

    def test_multi_term_crosses_artist_and_title(self, admin, make_track):
        make_track("Édith Piaf", "La Vie en Rose")
        make_track("Édith Piaf", "Non, je ne regrette rien")

        results = admin.get("/api/library/tracks", params={"q": "piaf vie rose"}).json()
        assert [r["title"] for r in results] == ["La Vie en Rose"]

    def test_unknown_term_returns_nothing(self, admin, make_track):
        make_track("Édith Piaf", "La Vie en Rose")
        assert admin.get("/api/library/tracks", params={"q": "metallica"}).json() == []

    def test_empty_query_returns_everything(self, admin, make_track):
        make_track("B", "Un")
        make_track("A", "Un")
        results = admin.get("/api/library/tracks").json()
        assert [r["artist"] for r in results] == ["A", "B"]

    def test_sorted_by_artist_then_title(self, admin, make_track):
        make_track("B", "Un")
        make_track("A", "Deux")
        make_track("A", "Un")
        results = admin.get("/api/library/tracks").json()
        assert [(r["artist"], r["title"]) for r in results] == [
            ("A", "Deux"), ("A", "Un"), ("B", "Un"),
        ]

    def test_limit_is_capped(self, admin, make_track):
        for index in range(5):
            make_track("Artiste", f"Titre {index}")
        assert len(admin.get("/api/library/tracks", params={"limit": 2}).json()) == 2
        assert admin.get("/api/library/tracks", params={"limit": 500}).status_code == 422
        assert admin.get("/api/library/tracks", params={"limit": 0}).status_code == 422

    def test_response_hides_disk_paths(self, admin, make_track):
        make_track("Artiste", "Titre")
        result = admin.get("/api/library/tracks").json()[0]
        assert set(result.keys()) == {
            "id", "artist", "title", "duration_seconds", "status", "has_lyrics",
        }

    def test_has_lyrics_reflects_file_presence(self, admin, make_track):
        make_track("Artiste", "Avec paroles")
        make_track("Artiste", "Sans paroles", lyrics_bytes=None, status=TrackStatus.LYRICS_MISSING)
        results = {r["title"]: r["has_lyrics"] for r in admin.get("/api/library/tracks").json()}
        assert results == {"Avec paroles": True, "Sans paroles": False}


class TestDetail:
    def test_detail(self, admin, make_track):
        track = make_track("Artiste", "Titre")
        response = admin.get(f"/api/library/tracks/{track.id}")
        assert response.status_code == 200
        assert response.json()["title"] == "Titre"

    def test_detail_unknown(self, admin):
        assert admin.get("/api/library/tracks/999").status_code == 404


class TestAudio:
    def test_vocal_and_instrumental_are_served(self, admin, make_track):
        track = make_track(
            "Artiste", "Titre", vocal_bytes=b"contenu-voix", instrumental_bytes=b"contenu-instru"
        )
        vocal = admin.get(f"/api/library/tracks/{track.id}/audio/vocal")
        assert vocal.status_code == 200
        assert vocal.content == b"contenu-voix"
        assert vocal.headers["content-type"] == "audio/ogg; codecs=opus"

        instrumental = admin.get(f"/api/library/tracks/{track.id}/audio/instrumental")
        assert instrumental.content == b"contenu-instru"

    def test_range_request_returns_partial_content(self, admin, make_track):
        track = make_track("Artiste", "Titre", vocal_bytes=b"0123456789")
        response = admin.get(
            f"/api/library/tracks/{track.id}/audio/vocal", headers={"Range": "bytes=2-5"}
        )
        assert response.status_code == 206
        assert response.content == b"2345"
        assert response.headers["content-range"] == "bytes 2-5/10"

    def test_unknown_track_is_404(self, admin):
        assert admin.get("/api/library/tracks/999/audio/vocal").status_code == 404

    def test_missing_file_on_disk_is_404(self, admin, make_track, settings):
        track = make_track("Artiste", "Titre")
        (settings.library_dir / track.vocal_path).unlink()
        assert admin.get(f"/api/library/tracks/{track.id}/audio/vocal").status_code == 404

    def test_invalid_kind_is_422(self, admin, make_track):
        track = make_track("Artiste", "Titre")
        assert admin.get(f"/api/library/tracks/{track.id}/audio/basse").status_code == 422

    def test_anonymous_is_rejected(self, client, make_track):
        track = make_track("Artiste", "Titre")
        assert client.get(f"/api/library/tracks/{track.id}/audio/vocal").status_code == 401


class TestLyricsRoute:
    def test_returns_parsed_lines_and_offset(self, admin, make_track):
        track = make_track(
            "Artiste", "Titre",
            lyrics_bytes="[00:01.00]Premier\n[00:02.00]Second\n".encode("utf-8"),
        )
        response = admin.get(f"/api/library/tracks/{track.id}/lyrics")
        assert response.status_code == 200
        body = response.json()
        assert body["offset_ms"] == 0
        assert body["lines"] == [
            {"time": 1.0, "text": "Premier", "words": None},
            {"time": 2.0, "text": "Second", "words": None},
        ]

    def test_joins_word_timings_when_words_file_matches(self, admin, make_track, settings):
        raw = "[00:01.00]Un deux\n[00:05.00]Trois\n"
        track = make_track("Artiste", "Titre", lyrics_bytes=raw.encode("utf-8"))
        document = {
            "version": 1,
            "lrc": lyrics_fingerprint(raw),
            "lignes": [
                {"t": 1.0, "txt": "Un deux", "mots": [
                    {"m": "Un", "d": 1.1, "f": 1.4}, {"m": "deux", "d": 1.6, "f": 2.0},
                ]},
                {"t": 5.0, "txt": "Trois", "mots": []},
            ],
        }
        words_path = (settings.library_dir / track.lyrics_path).with_name("words.json")
        words_path.write_text(json.dumps(document), encoding="utf-8")
        lines = admin.get(f"/api/library/tracks/{track.id}/lyrics").json()["lines"]
        assert lines[0]["words"] == [
            {"text": "Un", "start": 1.1, "end": 1.4},
            {"text": "deux", "start": 1.6, "end": 2.0},
        ]
        assert lines[1]["words"] is None

    def test_ignores_words_file_of_another_lyrics_version(self, admin, make_track, settings):
        track = make_track("Artiste", "Titre", lyrics_bytes=b"[00:01.00]Un deux\n")
        document = {
            "version": 1,
            "lrc": lyrics_fingerprint("[00:01.00]Une autre version\n"),
            "lignes": [{"t": 1.0, "txt": "Un deux", "mots": [{"m": "Un", "d": 1.1, "f": 1.4}]}],
        }
        words_path = (settings.library_dir / track.lyrics_path).with_name("words.json")
        words_path.write_text(json.dumps(document), encoding="utf-8")
        response = admin.get(f"/api/library/tracks/{track.id}/lyrics")
        assert response.status_code == 200
        assert response.json()["lines"] == [{"time": 1.0, "text": "Un deux", "words": None}]

    def test_track_without_lyrics_is_404(self, admin, make_track):
        track = make_track("Artiste", "Titre", lyrics_bytes=None, status=TrackStatus.LYRICS_MISSING)
        assert admin.get(f"/api/library/tracks/{track.id}/lyrics").status_code == 404

    def test_missing_file_on_disk_is_404(self, admin, make_track, settings):
        track = make_track("Artiste", "Titre")
        (settings.library_dir / track.lyrics_path).unlink()
        assert admin.get(f"/api/library/tracks/{track.id}/lyrics").status_code == 404

    def test_unknown_track_is_404(self, admin):
        assert admin.get("/api/library/tracks/999/lyrics").status_code == 404


class TestLyricsOffset:
    def test_updates_and_is_reflected_in_lyrics_response(self, admin, make_track):
        track = make_track("Artiste", "Titre")
        response = admin.put(f"/api/library/tracks/{track.id}/lyrics-offset", json={"offset_ms": 250})
        assert response.status_code == 200

        lyrics = admin.get(f"/api/library/tracks/{track.id}/lyrics").json()
        assert lyrics["offset_ms"] == 250

    def test_out_of_bounds_is_rejected(self, admin, make_track):
        track = make_track("Artiste", "Titre")
        url = f"/api/library/tracks/{track.id}/lyrics-offset"
        assert admin.put(url, json={"offset_ms": 20000}).status_code == 422
        assert admin.put(url, json={"offset_ms": -20000}).status_code == 422

    def test_unknown_track_is_404(self, admin):
        assert admin.put("/api/library/tracks/999/lyrics-offset", json={"offset_ms": 0}).status_code == 404


class TestSchemaMigration:
    def test_backfills_missing_folded_columns_idempotently(self, client):
        engine = client.app.state.engine
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO tracks (artist, title, artist_folded, title_folded, "
                    "duration_seconds, vocal_path, instrumental_path, status, source, created_at) "
                    "VALUES ('Édith Piaf', 'La Vie en Rose', '', '', 180.0, 'v.opus', 'i.opus', "
                    "'ready', 'server_pipeline', CURRENT_TIMESTAMP)"
                )
            )

        def folded_columns() -> tuple[str, str]:
            with engine.connect() as connection:
                row = connection.execute(
                    text("SELECT artist_folded, title_folded FROM tracks WHERE artist = 'Édith Piaf'")
                ).one()
            return row.artist_folded, row.title_folded

        apply_schema_migrations(engine)
        assert folded_columns() == ("edith piaf", "la vie en rose")

        apply_schema_migrations(engine)  # idempotent : ne casse rien au second passage
        assert folded_columns() == ("edith piaf", "la vie en rose")

    def test_recomputes_columns_folded_by_an_older_fold(self, client, make_track):
        track = make_track("Francis Cabrel", "Je l’aime à mourir")
        engine = client.app.state.engine
        with engine.begin() as connection:
            # Ancien `fold` : l'apostrophe typographique disparaissait.
            connection.execute(
                text("UPDATE tracks SET title_folded = 'je laime a mourir' WHERE id = :id"),
                {"id": track.id},
            )

        apply_schema_migrations(engine)

        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT title_folded FROM tracks WHERE id = :id"), {"id": track.id}
            ).scalar_one() == "je l aime a mourir"
