from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.config import Settings
from app.main import create_app

ADMIN_USER = "admin_test"
ADMIN_PASSWORD = "motdepasse-admin"
REMOTE_USER = "remote_test"
REMOTE_PASSWORD = "motdepasse-remote"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        session_secret="x" * 32,
        admin_user=ADMIN_USER,
        admin_password_hash=hash_password(ADMIN_PASSWORD),
        remote_user=REMOTE_USER,
        remote_password_hash=hash_password(REMOTE_PASSWORD),
        data_dir=tmp_path / "data",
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
