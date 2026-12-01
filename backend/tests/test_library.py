import pytest
from sqlalchemy import text

from app.db import apply_schema_migrations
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
            ("L'Important c'est la rose", "l'important c'est la rose"),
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
