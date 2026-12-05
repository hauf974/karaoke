import pytest

from app.models import (
    Evening,
    EveningStatus,
    ImportJob,
    ImportStatus,
    QueueEntry,
    QueueStatus,
    Singer,
    Track,
    TrackSource,
    TrackStatus,
)
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

PROTECTED = [
    ("get", "/api/admin/imports"),
    ("post", "/api/admin/imports"),
    ("post", "/api/admin/imports/batch"),
    ("get", "/api/admin/imports/1"),
    ("post", "/api/admin/imports/1/retry"),
    ("post", "/api/admin/imports/1/block"),
    ("post", "/api/admin/imports/1/unblock"),
    ("delete", "/api/admin/imports/1"),
    ("get", "/api/admin/library"),
    ("post", "/api/admin/library/upload"),
    ("put", "/api/admin/library/tracks/1"),
    ("delete", "/api/admin/library/tracks/1"),
    ("post", "/api/admin/library/tracks/1/replace"),
    ("get", "/api/admin/library/tracks/1/lyrics"),
    ("put", "/api/admin/library/tracks/1/lyrics"),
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

    def test_batch_creates_several_requests_under_the_batch_channel(self, admin):
        response = admin.post(
            "/api/admin/imports/batch",
            json={
                "items": [
                    {"artist": "Artiste A", "title": "Titre A"},
                    {"youtube_url": "https://www.youtube.com/watch?v=abc"},
                ]
            },
        )
        assert response.status_code == 201
        bodies = response.json()
        assert len(bodies) == 2
        assert {job["channel"] for job in bodies} == {"batch"}
        assert {job["status"] for job in bodies} == {"pending"}
        assert len(admin.get("/api/admin/imports").json()) == 2

    def test_batch_ignores_the_channel_given_per_item(self, admin):
        response = admin.post(
            "/api/admin/imports/batch",
            json={"items": [{"artist": "A", "title": "T", "channel": "client"}]},
        )
        assert response.json()[0]["channel"] == "batch"

    def test_batch_rejects_an_empty_list(self, admin):
        assert admin.post("/api/admin/imports/batch", json={"items": []}).status_code == 422

    def test_batch_rejects_an_incomplete_item(self, admin):
        response = admin.post(
            "/api/admin/imports/batch", json={"items": [{"artist": "Seul"}]}
        )
        assert response.status_code == 422
        assert admin.get("/api/admin/imports").json() == []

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

    def set_job_status(self, admin, job_id, job_status, **extra):
        with admin.app.state.session_factory() as session:
            job = session.get(ImportJob, job_id)
            job.status = job_status
            for key, value in extra.items():
                setattr(job, key, value)
            session.commit()

    def test_filter_by_status(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        admin.post("/api/admin/imports", json={"artist": "Artiste", "title": "Autre"})
        self.set_job_status(admin, created["id"], ImportStatus.ERROR)

        response = admin.get("/api/admin/imports", params={"status": "error"})
        assert [job["id"] for job in response.json()] == [created["id"]]

    def test_filter_by_channel(self, admin):
        admin.post("/api/admin/imports", json={"artist": "Artiste", "title": "Titre"})
        batch = admin.post(
            "/api/admin/imports",
            json={"artist": "Artiste", "title": "Lot", "channel": "batch"},
        ).json()

        response = admin.get("/api/admin/imports", params={"channel": "batch"})
        assert [job["id"] for job in response.json()] == [batch["id"]]

    def test_retry_from_error_clears_state(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        self.set_job_status(
            admin,
            created["id"],
            ImportStatus.ERROR,
            error_message="échec",
            assigned_agent_id="agent-1",
        )

        response = admin.post(f"/api/admin/imports/{created['id']}/retry")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "pending"
        assert body["error_message"] is None
        assert body["assigned_agent_id"] is None

    def test_retry_from_to_check_sets_bypass(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        self.set_job_status(admin, created["id"], ImportStatus.TO_CHECK)

        response = admin.post(f"/api/admin/imports/{created['id']}/retry")
        assert response.status_code == 200
        assert response.json()["status"] == "pending"
        with admin.app.state.session_factory() as session:
            job = session.get(ImportJob, created["id"])
            assert job.bypass_reliability_check is True

    def test_retry_rejected_from_pending(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        assert admin.post(f"/api/admin/imports/{created['id']}/retry").status_code == 409

    def test_retry_unknown(self, admin):
        assert admin.post("/api/admin/imports/999/retry").status_code == 404

    def test_block_then_unblock(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()

        blocked = admin.post(f"/api/admin/imports/{created['id']}/block")
        assert blocked.status_code == 200
        assert blocked.json()["status"] == "blocked"

        unblocked = admin.post(f"/api/admin/imports/{created['id']}/unblock")
        assert unblocked.status_code == 200
        assert unblocked.json()["status"] == "pending"

    def test_block_rejected_from_done(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        self.set_job_status(admin, created["id"], ImportStatus.DONE)
        assert admin.post(f"/api/admin/imports/{created['id']}/block").status_code == 409

    def test_unblock_rejected_if_not_blocked(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        assert admin.post(f"/api/admin/imports/{created['id']}/unblock").status_code == 409

    def test_block_unknown(self, admin):
        assert admin.post("/api/admin/imports/999/block").status_code == 404

    def test_unblock_unknown(self, admin):
        assert admin.post("/api/admin/imports/999/unblock").status_code == 404

    def test_delete_removes_the_request(self, admin):
        created = admin.post(
            "/api/admin/imports", json={"artist": "Artiste", "title": "Titre"}
        ).json()
        assert admin.delete(f"/api/admin/imports/{created['id']}").status_code == 204
        assert admin.get("/api/admin/imports").json() == []

    def test_delete_unknown(self, admin):
        assert admin.delete("/api/admin/imports/999").status_code == 404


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

    def test_update_metadata_corrects_artist_and_title(self, admin, make_track):
        track = make_track(artist="Artsite", title="Titre")
        response = admin.put(
            f"/api/admin/library/tracks/{track.id}",
            json={"artist": "Artiste", "status": "to_check"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["artist"] == "Artiste"
        assert body["title"] == "Titre"
        assert body["status"] == "to_check"

    def test_update_metadata_rejects_empty_values(self, admin, make_track):
        track = make_track()
        response = admin.put(f"/api/admin/library/tracks/{track.id}", json={"artist": "  "})
        assert response.status_code == 422

    def test_update_metadata_unknown_track(self, admin):
        response = admin.put("/api/admin/library/tracks/999", json={"artist": "Artiste"})
        assert response.status_code == 404

    def test_delete_track_removes_row_and_files(self, admin, make_track, settings):
        track = make_track()
        paths = [
            settings.library_dir / track.vocal_path,
            settings.library_dir / track.instrumental_path,
        ]
        for path in paths:
            assert path.is_file()

        response = admin.delete(f"/api/admin/library/tracks/{track.id}")
        assert response.status_code == 204
        assert admin.get("/api/admin/library").json() == []
        for path in paths:
            assert not path.exists()

    def test_delete_track_unknown(self, admin):
        assert admin.delete("/api/admin/library/tracks/999").status_code == 404

    def test_delete_track_rejects_if_active_in_open_evening(self, admin, make_track):
        track = make_track()
        with admin.app.state.session_factory() as session:
            evening = Evening(session_code="ABCD1234", status=EveningStatus.OPEN)
            session.add(evening)
            session.flush()
            singer = Singer(evening_id=evening.id, name="Kevin")
            session.add(singer)
            session.flush()
            session.add(
                QueueEntry(
                    evening_id=evening.id,
                    track_id=track.id,
                    singer_id=singer.id,
                    status=QueueStatus.WAITING,
                )
            )
            session.commit()

        response = admin.delete(f"/api/admin/library/tracks/{track.id}")
        assert response.status_code == 409
        assert admin.get("/api/admin/library").json() != []

    def test_delete_track_allowed_if_removed_from_evening(self, admin, make_track):
        track = make_track()
        with admin.app.state.session_factory() as session:
            evening = Evening(session_code="ABCD1234", status=EveningStatus.OPEN)
            session.add(evening)
            session.flush()
            singer = Singer(evening_id=evening.id, name="Kevin")
            session.add(singer)
            session.flush()
            session.add(
                QueueEntry(
                    evening_id=evening.id,
                    track_id=track.id,
                    singer_id=singer.id,
                    status=QueueStatus.REMOVED,
                )
            )
            session.commit()

        assert admin.delete(f"/api/admin/library/tracks/{track.id}").status_code == 204

    def test_get_lyrics_content_returns_raw_text(self, admin, make_track):
        content = "[00:01.00]Ligne un\n[00:02.00]Ligne deux\n"
        track = make_track(lyrics_bytes=content.encode())
        response = admin.get(f"/api/admin/library/tracks/{track.id}/lyrics")
        assert response.status_code == 200
        assert response.json()["content"] == content

    def test_get_lyrics_content_empty_when_missing(self, admin, make_track):
        track = make_track(lyrics_bytes=None, status=TrackStatus.LYRICS_MISSING)
        response = admin.get(f"/api/admin/library/tracks/{track.id}/lyrics")
        assert response.status_code == 200
        assert response.json()["content"] == ""

    def test_get_lyrics_content_unknown_track(self, admin):
        assert admin.get("/api/admin/library/tracks/999/lyrics").status_code == 404

    def test_update_lyrics_content_writes_file_and_fixes_status(self, admin, settings, make_track):
        track = make_track(lyrics_bytes=None, status=TrackStatus.LYRICS_MISSING)
        content = "[00:00.00]Nouvelle ligne\n"

        response = admin.put(
            f"/api/admin/library/tracks/{track.id}/lyrics", json={"content": content}
        )

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ready"
        assert body["lyrics_path"] is not None
        assert (settings.library_dir / body["lyrics_path"]).read_text(encoding="utf-8") == content

    def test_update_lyrics_content_rejects_unparseable_text(self, admin, make_track):
        track = make_track()
        response = admin.put(
            f"/api/admin/library/tracks/{track.id}/lyrics", json={"content": "pas de paroles ici"}
        )
        assert response.status_code == 422

    def test_update_lyrics_content_does_not_clear_to_check_status(self, admin, make_track):
        track = make_track(status=TrackStatus.TO_CHECK)
        response = admin.put(
            f"/api/admin/library/tracks/{track.id}/lyrics", json={"content": "[00:00.00]Ligne\n"}
        )
        assert response.status_code == 200
        assert response.json()["status"] == "to_check"

    def test_update_lyrics_content_unknown_track(self, admin):
        response = admin.put(
            "/api/admin/library/tracks/999/lyrics", json={"content": "[00:00.00]Ligne\n"}
        )
        assert response.status_code == 404


class TestSettings:
    def test_default_value(self, admin):
        response = admin.get("/api/admin/settings")
        assert response.status_code == 200
        assert response.json() == {
            "processing_location": "local",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "queue_auto_sort_on_add": True,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
            "alert_channel": "none",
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
            "queue_auto_sort_on_add": True,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
            "alert_channel": "none",
        }
        assert admin.get("/api/admin/settings").json() == {
            "processing_location": "server",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "queue_auto_sort_on_add": True,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
            "alert_channel": "none",
        }

        admin.put("/api/admin/settings", json={"processing_location": "local"})
        assert admin.get("/api/admin/settings").json() == {
            "processing_location": "local",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "queue_auto_sort_on_add": True,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
            "alert_channel": "none",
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
            "queue_auto_sort_on_add": True,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
            "alert_channel": "none",
        }

    def test_empty_update_changes_nothing(self, admin):
        admin.put("/api/admin/settings", json={"processing_location": "server"})
        response = admin.put("/api/admin/settings", json={})
        assert response.json() == {
            "processing_location": "server",
            "audio_effects_enabled": False,
            "queue_sort_algorithm": "equite_jamais_chante",
            "queue_limit_per_singer": 3,
            "queue_auto_sort_on_add": True,
            "inter_song_wait_seconds": 5,
            "banner_enabled": True,
            "announcement_display_seconds": 10,
            "announcement_pause_seconds": 20,
            "next_singer_lead_seconds": 30,
            "waiting_screen_enabled": True,
            "autonomous_mode": False,
            "alert_channel": "none",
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

    def test_alert_channel_is_written_and_read_back(self, admin):
        response = admin.put("/api/admin/settings", json={"alert_channel": "telegram"})
        assert response.status_code == 200
        assert response.json()["alert_channel"] == "telegram"
        assert admin.get("/api/admin/settings").json()["alert_channel"] == "telegram"

        admin.put("/api/admin/settings", json={"alert_channel": "email"})
        assert admin.get("/api/admin/settings").json()["alert_channel"] == "email"

    def test_alert_channel_rejects_unknown_value(self, admin):
        response = admin.put("/api/admin/settings", json={"alert_channel": "sms"})
        assert response.status_code == 422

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
