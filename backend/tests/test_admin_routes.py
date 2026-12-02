import pytest

from app.models import ImportJob, ImportStatus, Track, TrackSource, TrackStatus
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

PROTECTED = [
    ("get", "/api/admin/imports"),
    ("post", "/api/admin/imports"),
    ("get", "/api/admin/imports/1"),
    ("get", "/api/admin/library"),
    ("post", "/api/admin/library/upload"),
    ("get", "/api/admin/settings"),
    ("put", "/api/admin/settings"),
]


@pytest.fixture
def admin(client):
    response = client.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
    assert response.status_code == 200
    return client


@pytest.mark.parametrize("method, url", PROTECTED)
def test_routes_reject_anonymous(client, method, url):
    assert getattr(client, method)(url).status_code == 401


@pytest.mark.parametrize("method, url", PROTECTED)
def test_routes_reject_remote_session(client, method, url):
    client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert getattr(client, method)(url).status_code == 401


class TestImports:
    def test_create_by_url(self, admin):
        response = admin.post(
            "/api/admin/imports",
            json={"youtube_url": "https://www.youtube.com/watch?v=abc"},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "pending"
        assert body["youtube_url"] == "https://www.youtube.com/watch?v=abc"
        assert body["artist"] is None
        assert body["track_id"] is None

    def test_create_by_artist_and_title(self, admin):
        response = admin.post(
            "/api/admin/imports", json={"artist": " Artiste ", "title": "Titre"}
        )
        assert response.status_code == 201
        assert response.json()["artist"] == "Artiste"
        assert response.json()["youtube_url"] is None

    def test_channel_defaults_to_admin(self, admin):
        body = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        assert body["channel"] == "admin"
        assert body["assigned_agent_id"] is None
        assert body["attempts"] == 0

    def test_channel_can_be_given(self, admin):
        body = admin.post(
            "/api/admin/imports",
            json={"artist": "Artiste", "title": "Titre", "channel": "batch"},
        ).json()
        assert body["channel"] == "batch"

    def test_unknown_channel_is_rejected(self, admin):
        response = admin.post(
            "/api/admin/imports",
            json={"artist": "Artiste", "title": "Titre", "channel": "inconnu"},
        )
        assert response.status_code == 422

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"artist": "Artiste"},
            {"title": "Titre"},
            {"artist": "  ", "title": "Titre"},
            {"youtube_url": "   "},
            {"youtube_url": "ftp://exemple.org/video"},
            {"youtube_url": "pas une adresse"},
        ],
    )
    def test_rejects_incomplete_reference(self, admin, payload):
        response = admin.post("/api/admin/imports", json=payload)
        assert response.status_code == 422

    def test_list_newest_first(self, admin):
        for index in range(3):
            admin.post(
                "/api/admin/imports",
                json={"artist": "Artiste", "title": f"Titre {index}"},
            )
        titles = [job["title"] for job in admin.get("/api/admin/imports").json()]
        assert titles == ["Titre 2", "Titre 1", "Titre 0"]

    def test_pagination(self, admin):
        for index in range(5):
            admin.post(
                "/api/admin/imports",
                json={"artist": "Artiste", "title": f"Titre {index}"},
            )
        page = admin.get("/api/admin/imports", params={"limit": 2, "offset": 1})
        assert [job["title"] for job in page.json()] == ["Titre 3", "Titre 2"]
        assert admin.get("/api/admin/imports", params={"limit": 0}).status_code == 422

    def test_detail(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        response = admin.get(f"/api/admin/imports/{created['id']}")
        assert response.status_code == 200
        assert response.json() == created

    def test_detail_unknown(self, admin):
        assert admin.get("/api/admin/imports/999").status_code == 404

    def test_reflects_worker_updates(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        with admin.app.state.session_factory() as session:
            job = session.get(ImportJob, created["id"])
            job.status = ImportStatus.ERROR
            job.error_message = "échec"
            session.commit()
        body = admin.get(f"/api/admin/imports/{created['id']}").json()
        assert body["status"] == "error"
        assert body["error_message"] == "échec"


class TestLibrary:
    def test_empty_library(self, admin):
        response = admin.get("/api/admin/library")
        assert response.status_code == 200
        assert response.json() == []

    def test_library_sorted_by_artist_then_title(self, admin):
        with admin.app.state.session_factory() as session:
            for artist, title in [("B", "Un"), ("A", "Deux"), ("A", "Un")]:
                session.add(
                    Track(
                        artist=artist,
                        title=title,
                        duration_seconds=120,
                        vocal_path="v.opus",
                        instrumental_path="i.opus",
                        status=TrackStatus.READY,
                        source=TrackSource.SERVER_PIPELINE,
                    )
                )
            session.commit()
        tracks = admin.get("/api/admin/library").json()
        assert [(t["artist"], t["title"]) for t in tracks] == [
            ("A", "Deux"),
            ("A", "Un"),
            ("B", "Un"),
        ]
        assert tracks[0]["status"] == "ready"
        assert tracks[0]["source"] == "server_pipeline"


class TestSettings:
    def test_default_value(self, admin):
        response = admin.get("/api/admin/settings")
        assert response.status_code == 200
        assert response.json() == {
            "processing_location": "local",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
        }

    def test_write_then_read(self, admin):
        response = admin.put(
            "/api/admin/settings", json={"processing_location": "server"}
        )
        assert response.status_code == 200
        assert response.json() == {
            "processing_location": "server",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
        }
        assert admin.get("/api/admin/settings").json() == {
            "processing_location": "server",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
        }

        admin.put("/api/admin/settings", json={"processing_location": "local"})
        assert admin.get("/api/admin/settings").json() == {
            "processing_location": "local",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
        }

    def test_value_out_of_domain(self, admin):
        response = admin.put(
            "/api/admin/settings", json={"processing_location": "cloud"}
        )
        assert response.status_code == 422
        assert admin.get("/api/admin/settings").json() == {
            "processing_location": "local",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
        }

    def test_empty_update_changes_nothing(self, admin):
        admin.put("/api/admin/settings", json={"processing_location": "server"})
        response = admin.put("/api/admin/settings", json={})
        assert response.json() == {
            "processing_location": "server",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
        }

    def test_queue_settings_are_written_and_read_back(self, admin):
        response = admin.put(
            "/api/admin/settings",
            json={
                "queue_sort_algorithm": "equite_jamais_chante",
                "queue_limit_per_singer": 5,
                "inter_song_wait_seconds": 10,
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["queue_limit_per_singer"] == 5
        assert body["inter_song_wait_seconds"] == 10

        assert admin.get("/api/admin/settings").json()["queue_limit_per_singer"] == 5

    def test_queue_limit_per_singer_rejects_zero(self, admin):
        response = admin.put(
            "/api/admin/settings", json={"queue_limit_per_singer": 0}
        )
        assert response.status_code == 422

    def test_audio_effects_enabled_is_written_and_read_back(self, admin):
        response = admin.put("/api/admin/settings", json={"audio_effects_enabled": True})
        assert response.status_code == 200
        assert response.json()["audio_effects_enabled"] is True
        assert admin.get("/api/admin/settings").json()["audio_effects_enabled"] is True

        admin.put("/api/admin/settings", json={"audio_effects_enabled": False})
        assert admin.get("/api/admin/settings").json()["audio_effects_enabled"] is False

    def test_autonomous_mode_is_written_and_read_back(self, admin):
        response = admin.put("/api/admin/settings", json={"autonomous_mode": True})
        assert response.status_code == 200
        assert response.json()["autonomous_mode"] is True
        assert admin.get("/api/admin/settings").json()["autonomous_mode"] is True

        admin.put("/api/admin/settings", json={"autonomous_mode": False})
        assert admin.get("/api/admin/settings").json()["autonomous_mode"] is False

    def test_display_settings_are_written_and_read_back(self, admin):
        response = admin.put(
            "/api/admin/settings",
            json={
                "banner_enabled": False,
                "announcement_display_seconds": 8,
                "announcement_pause_seconds": 15,
                "next_singer_lead_seconds": 20,
                "waiting_screen_enabled": False,
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["banner_enabled"] is False
        assert body["announcement_display_seconds"] == 8
        assert body["announcement_pause_seconds"] == 15
        assert body["next_singer_lead_seconds"] == 20
        assert body["waiting_screen_enabled"] is False

        reread = admin.get("/api/admin/settings").json()
        assert reread["banner_enabled"] is False
        assert reread["announcement_display_seconds"] == 8
        assert reread["waiting_screen_enabled"] is False

    def test_announcement_display_seconds_rejects_zero(self, admin):
        response = admin.put(
            "/api/admin/settings", json={"announcement_display_seconds": 0}
        )
        assert response.status_code == 422

    def test_announcement_pause_seconds_allows_zero(self, admin):
        response = admin.put(
            "/api/admin/settings", json={"announcement_pause_seconds": 0}
        )
        assert response.status_code == 200
        assert response.json()["announcement_pause_seconds"] == 0

    def test_next_singer_lead_seconds_rejects_negative(self, admin):
        response = admin.put(
            "/api/admin/settings", json={"next_singer_lead_seconds": -1}
        )
        assert response.status_code == 422
