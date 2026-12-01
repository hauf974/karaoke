import itertools
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.config import Settings
from app.main import create_app
from app.models import Track, TrackSource, TrackStatus

ADMIN_PASSWORD = "motdepasse-admin"
REMOTE_PASSWORD = "motdepasse-remote"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        session_secret="x" * 32,
        admin_password_hash=hash_password(ADMIN_PASSWORD),
        remote_password_hash=hash_password(REMOTE_PASSWORD),
        data_dir=tmp_path / "data",
        library_dir=tmp_path / "library",
        static_dir=tmp_path / "static",
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    app = create_app(settings)
    from app.config import get_settings

    app.dependency_overrides[get_settings] = lambda: settings
    for sub in app.routes:
        app_obj = getattr(sub, "app", None)
        if app_obj is not None and hasattr(app_obj, "dependency_overrides"):
            app_obj.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def make_track(client: TestClient, settings: Settings):
    """Insère une piste directement en base, avec des fichiers factices sur disque.

    Évite de passer par un bundle zip réel (coûteux, appelle ffmpeg) pour les tests
    qui n'ont besoin que d'une piste présente en base et joignable sur disque.
    """
    counter = itertools.count(1)

    def create(
        artist: str = "Artiste",
        title: str = "Titre",
        *,
        duration_seconds: float = 180.0,
        status: TrackStatus = TrackStatus.READY,
        source: TrackSource = TrackSource.SERVER_PIPELINE,
        vocal_bytes: bytes = b"vocal",
        instrumental_bytes: bytes = b"instrumental",
        lyrics_bytes: bytes | None = b"[00:00.00]Paroles de test\n",
    ) -> Track:
        relative = Path(f"piste-{next(counter)}")
        directory = settings.library_dir / relative
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "vocal.opus").write_bytes(vocal_bytes)
        (directory / "instrumental.opus").write_bytes(instrumental_bytes)
        lyrics_path = None
        if lyrics_bytes is not None:
            (directory / "lyrics.lrc").write_bytes(lyrics_bytes)
            lyrics_path = str(relative / "lyrics.lrc")

        with client.app.state.session_factory() as session:
            track = Track(
                artist=artist,
                title=title,
                duration_seconds=duration_seconds,
                vocal_path=str(relative / "vocal.opus"),
                instrumental_path=str(relative / "instrumental.opus"),
                lyrics_path=lyrics_path,
                status=status,
                source=source,
            )
            session.add(track)
            session.commit()
            session.refresh(track)
            session.expunge(track)
            return track

    return create
