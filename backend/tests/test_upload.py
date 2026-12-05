import io
import json
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import ImportJob, ImportStatus, Track, TrackSource, TrackStatus
from tests.conftest import ADMIN_PASSWORD

METADATA = {
    "artist": "Édith Piaf",
    "title": "La Vie en rose",
    "duration_seconds": 3.0,
    "source": "local_bundle",
}


def make_opus(path: Path, seconds: float = 3.0) -> bytes:
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
         "-c:a", "libopus", "-b:a", "96k", str(path)],
        check=True,
    )
    return path.read_bytes()


@pytest.fixture(scope="module")
def opus_bytes(tmp_path_factory) -> bytes:
    return make_opus(tmp_path_factory.mktemp("opus") / "tone.opus")


def make_bundle(opus_bytes, metadata=METADATA, lyrics=True, extra=None, omit=()) -> bytes:
    files = {
        "vocal.opus": opus_bytes,
        "instrumental.opus": opus_bytes,
        "metadata.json": json.dumps(metadata).encode(),
    }
    if lyrics:
        files["lyrics.lrc"] = b"[00:01.00] Ligne"
    files.update(extra or {})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            if name not in omit:
                archive.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def admin(client):
    client.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
    return client


def upload(client, content: bytes, field="bundle", job_id=None):
    return client.post(
        "/api/admin/library/upload",
        files={field: ("bundle.zip", content, "application/zip")},
        data={} if job_id is None else {"job_id": str(job_id)},
    )


def replace(client, track_id: int, content: bytes, field="bundle"):
    return client.post(
        f"/api/admin/library/tracks/{track_id}/replace",
        files={field: ("bundle.zip", content, "application/zip")},
    )


def stored_tracks(client) -> list[Track]:
    with client.app.state.session_factory() as session:
        return list(session.scalars(select(Track)))


def test_valid_bundle_is_added_to_the_library(admin, settings, opus_bytes):
    response = upload(admin, make_bundle(opus_bytes))

    assert response.status_code == 201
    body = response.json()
    assert (body["artist"], body["title"]) == ("Édith Piaf", "La Vie en rose")
    assert body["status"] == "ready"
    assert body["source"] == "local_bundle"
    assert body["duration_seconds"] == pytest.approx(3.0, abs=0.3)
    assert body["vocal_path"] == "edith-piaf/la-vie-en-rose/vocal.opus"
    assert body["lyrics_path"] == "edith-piaf/la-vie-en-rose/lyrics.lrc"
    for relative in (body["vocal_path"], body["instrumental_path"], body["lyrics_path"]):
        assert (settings.library_dir / relative).is_file()
    assert not (settings.library_dir / "edith-piaf/la-vie-en-rose/metadata.json").exists()
    assert [t.id for t in stored_tracks(admin)] == [body["id"]]
    assert [t["id"] for t in admin.get("/api/admin/library").json()] == [body["id"]]


def test_bundle_without_lyrics_is_flagged(admin, opus_bytes):
    response = upload(admin, make_bundle(opus_bytes, lyrics=False))
    assert response.status_code == 201
    assert response.json()["status"] == "lyrics_missing"
    assert response.json()["lyrics_path"] is None


def test_no_staging_leftovers(admin, settings, opus_bytes):
    upload(admin, make_bundle(opus_bytes))
    upload(admin, b"pas un zip")
    assert sorted(p.name for p in settings.library_dir.iterdir()) == ["edith-piaf"]


def test_corrupted_zip_is_rejected(admin, settings):
    response = upload(admin, b"PK\x03\x04 ceci n'est pas un vrai zip")
    assert response.status_code == 422
    assert "zip" in response.json()["detail"]
    assert stored_tracks(admin) == []


def test_truncated_zip_is_rejected(admin, opus_bytes):
    content = make_bundle(opus_bytes)
    assert upload(admin, content[: len(content) // 2]).status_code == 422
    assert stored_tracks(admin) == []


@pytest.mark.parametrize(
    "metadata",
    [
        {k: v for k, v in METADATA.items() if k != "artist"},
        {k: v for k, v in METADATA.items() if k != "title"},
        {k: v for k, v in METADATA.items() if k != "duration_seconds"},
        {**METADATA, "artist": "  "},
        {**METADATA, "duration_seconds": -1},
        {**METADATA, "duration_seconds": "3"},
        {**METADATA, "source": "server_pipeline"},
        {k: v for k, v in METADATA.items() if k != "source"},
    ],
)
def test_incomplete_metadata_is_rejected(admin, opus_bytes, metadata):
    response = upload(admin, make_bundle(opus_bytes, metadata=metadata))
    assert response.status_code == 422
    assert "metadata.json" in response.json()["detail"]
    assert stored_tracks(admin) == []


def test_metadata_must_be_json(admin, opus_bytes):
    content = make_bundle(opus_bytes, extra={"metadata.json": b"{pas du json"})
    assert upload(admin, content).status_code == 422


@pytest.mark.parametrize("missing", ["vocal.opus", "instrumental.opus", "metadata.json"])
def test_missing_file_is_rejected(admin, opus_bytes, missing):
    response = upload(admin, make_bundle(opus_bytes, omit=(missing,)))
    assert response.status_code == 422
    assert missing in response.json()["detail"]


@pytest.mark.parametrize("name", ["../evil.opus", "/etc/passwd", "sous/dossier.opus", "notes.txt"])
def test_unexpected_files_are_rejected(admin, settings, opus_bytes, name):
    response = upload(admin, make_bundle(opus_bytes, extra={name: b"x"}))
    assert response.status_code == 422
    assert not (settings.library_dir.parent / "evil.opus").exists()


def test_non_opus_audio_is_rejected(admin, tmp_path, opus_bytes):
    wav = tmp_path / "tone.wav"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "sine=duration=3", str(wav)],
        check=True,
    )
    content = make_bundle(opus_bytes, extra={"vocal.opus": wav.read_bytes()})
    response = upload(admin, content)
    assert response.status_code == 422
    assert "opus" in response.json()["detail"]


def test_garbage_audio_is_rejected(admin, opus_bytes):
    content = make_bundle(opus_bytes, extra={"instrumental.opus": b"du bruit, pas de l'audio"})
    assert upload(admin, content).status_code == 422


def test_announced_duration_must_match_the_audio(admin, opus_bytes):
    response = upload(admin, make_bundle(opus_bytes, metadata={**METADATA, "duration_seconds": 60}))
    assert response.status_code == 422
    assert "durée" in response.json()["detail"].lower()
    assert stored_tracks(admin) == []


def test_stems_must_have_the_same_duration(admin, tmp_path, opus_bytes):
    longer = make_opus(tmp_path / "long.opus", seconds=30)
    response = upload(admin, make_bundle(opus_bytes, extra={"instrumental.opus": longer}))
    assert response.status_code == 422


def test_duplicate_title_is_refused_and_keeps_the_original(admin, settings, opus_bytes):
    assert upload(admin, make_bundle(opus_bytes)).status_code == 201
    response = upload(admin, make_bundle(opus_bytes, lyrics=False))
    assert response.status_code == 409
    assert len(stored_tracks(admin)) == 1
    assert (settings.library_dir / "edith-piaf/la-vie-en-rose/lyrics.lrc").is_file()


def test_missing_bundle_field(admin):
    assert upload(admin, b"x", field="autre").status_code == 422


def test_upload_registers_track_source(admin, opus_bytes):
    upload(admin, make_bundle(opus_bytes))
    track = stored_tracks(admin)[0]
    assert track.source is TrackSource.LOCAL_BUNDLE
    assert track.status is TrackStatus.READY


def make_running_job(client) -> int:
    with client.app.state.session_factory() as session:
        job = ImportJob(
            artist="Édith Piaf",
            title="La Vie en rose",
            status=ImportStatus.RUNNING,
            assigned_agent_id="agent-1",
            locked_until=datetime(2026, 12, 1, tzinfo=UTC),
            attempts=1,
        )
        session.add(job)
        session.commit()
        return job.id


def stored_job(client, job_id: int) -> ImportJob:
    with client.app.state.session_factory() as session:
        return session.get(ImportJob, job_id)


def test_upload_with_job_id_links_the_track_and_closes_the_job(admin, opus_bytes):
    job_id = make_running_job(admin)

    response = upload(admin, make_bundle(opus_bytes), job_id=job_id)

    assert response.status_code == 201
    job = stored_job(admin, job_id)
    assert job.status is ImportStatus.DONE
    assert job.track_id == response.json()["id"]
    assert (job.assigned_agent_id, job.locked_until, job.error_message) == (None, None, None)


def test_upload_with_job_id_and_no_lyrics_flags_the_job(admin, opus_bytes):
    job_id = make_running_job(admin)

    response = upload(admin, make_bundle(opus_bytes, lyrics=False), job_id=job_id)

    assert response.status_code == 201
    job = stored_job(admin, job_id)
    assert job.status is ImportStatus.LYRICS_MISSING
    assert job.track_id == response.json()["id"]


def test_upload_for_an_unknown_job_is_404_and_stores_nothing(admin, settings, opus_bytes):
    response = upload(admin, make_bundle(opus_bytes), job_id=999)

    assert response.status_code == 404
    assert stored_tracks(admin) == []
    assert not (settings.library_dir / "edith-piaf").exists()


def test_job_id_must_be_numeric(admin, opus_bytes):
    response = upload(admin, make_bundle(opus_bytes), job_id="abc")
    assert response.status_code == 422
    assert stored_tracks(admin) == []


def test_refused_upload_leaves_the_job_untouched(admin, opus_bytes):
    assert upload(admin, make_bundle(opus_bytes)).status_code == 201
    job_id = make_running_job(admin)

    response = upload(admin, make_bundle(opus_bytes), job_id=job_id)

    assert response.status_code == 409
    job = stored_job(admin, job_id)
    assert (job.status, job.track_id, job.assigned_agent_id) == (
        ImportStatus.RUNNING,
        None,
        "agent-1",
    )


def test_upload_without_job_id_leaves_other_jobs_alone(admin, opus_bytes):
    job_id = make_running_job(admin)

    assert upload(admin, make_bundle(opus_bytes)).status_code == 201

    job = stored_job(admin, job_id)
    assert (job.status, job.track_id) == (ImportStatus.RUNNING, None)


def test_replace_track_overwrites_audio_and_duration(admin, settings, tmp_path):
    original_audio = make_opus(tmp_path / "orig.opus", seconds=3.0)
    created = upload(
        admin, make_bundle(original_audio, metadata={**METADATA, "duration_seconds": 3.0})
    ).json()
    track_id = created["id"]

    new_audio = make_opus(tmp_path / "new.opus", seconds=5.0)
    response = replace(
        admin, track_id, make_bundle(new_audio, metadata={**METADATA, "duration_seconds": 5.0})
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == track_id
    assert body["duration_seconds"] == pytest.approx(5.0, abs=0.3)
    assert (settings.library_dir / body["vocal_path"]).read_bytes() == new_audio
    assert len(stored_tracks(admin)) == 1


def test_replace_track_keeps_existing_lyrics_when_bundle_has_none(admin, opus_bytes):
    created = upload(admin, make_bundle(opus_bytes, lyrics=True)).json()

    response = replace(admin, created["id"], make_bundle(opus_bytes, lyrics=False))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["lyrics_path"] == created["lyrics_path"]


def test_replace_track_adds_lyrics_when_bundle_has_some(admin, opus_bytes):
    created = upload(admin, make_bundle(opus_bytes, lyrics=False)).json()
    assert created["status"] == "lyrics_missing"

    response = replace(admin, created["id"], make_bundle(opus_bytes, lyrics=True))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["lyrics_path"] is not None


def test_replace_track_rejects_mismatched_metadata(admin, opus_bytes):
    created = upload(admin, make_bundle(opus_bytes)).json()

    response = replace(
        admin,
        created["id"],
        make_bundle(opus_bytes, metadata={**METADATA, "artist": "Autre artiste"}),
    )

    assert response.status_code == 422
    assert stored_tracks(admin)[0].artist == "Édith Piaf"


def test_replace_track_unknown(admin, opus_bytes):
    assert replace(admin, 999, make_bundle(opus_bytes)).status_code == 404


def test_replace_track_rejects_corrupted_zip(admin, opus_bytes):
    created = upload(admin, make_bundle(opus_bytes)).json()

    response = replace(admin, created["id"], b"pas un zip")

    assert response.status_code == 422
    assert stored_tracks(admin)[0].id == created["id"]


def lyrics_search(client, q: str) -> list[int]:
    response = client.get("/api/library/lyrics-search", params={"q": q})
    return [track["id"] for track in response.json()]


def bundle_with_lyrics(opus_bytes, lyrics: str) -> bytes:
    return make_bundle(opus_bytes, extra={"lyrics.lrc": f"[00:01.00] {lyrics}".encode()})


def test_upload_indexes_the_lyrics(admin, opus_bytes):
    created = upload(admin, bundle_with_lyrics(opus_bytes, "Quand il me prend dans ses bras")).json()
    assert lyrics_search(admin, "prend bras") == [created["id"]]


def test_replace_reindexes_lyrics_only_when_the_bundle_has_some(admin, opus_bytes):
    created = upload(admin, bundle_with_lyrics(opus_bytes, "Ancien texte")).json()

    replace(admin, created["id"], make_bundle(opus_bytes, lyrics=False))
    assert lyrics_search(admin, "ancien") == [created["id"]]

    replace(admin, created["id"], bundle_with_lyrics(opus_bytes, "Nouveau texte"))
    assert lyrics_search(admin, "ancien") == []
    assert lyrics_search(admin, "nouveau") == [created["id"]]
