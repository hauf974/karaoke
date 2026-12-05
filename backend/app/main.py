import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .config import Settings, get_settings
from .db import (
    apply_schema_migrations,
    create_db_engine,
    create_session_factory,
    initialise_schema,
)
from .evening_service import recover_interrupted_songs
from .lyrics_index import backfill_lyrics_index
from .maintenance import run_maintenance
from .playback import PlaybackHub
from .routes import (
    admin,
    admin_agents,
    admin_announcements,
    admin_imports,
    admin_library,
    admin_settings,
    client,
    health,
    library,
    remote,
    remote_display,
    remote_evening,
    remote_queue,
    remote_requests,
)
from .routes import playback as playback_routes


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_db_engine(settings.database_path)
        initialise_schema(engine)
        apply_schema_migrations(engine)
        session_factory = create_session_factory(engine)
        with session_factory() as startup_session:
            recover_interrupted_songs(startup_session)
            backfill_lyrics_index(startup_session, settings.library_dir)
        playback = PlaybackHub(session_factory)
        for target in (app, api):
            target.state.engine = engine
            target.state.session_factory = session_factory
            target.state.playback = playback
        maintenance = asyncio.create_task(run_maintenance(session_factory))
        try:
            yield
        finally:
            maintenance.cancel()
            with suppress(asyncio.CancelledError):
                await maintenance
            engine.dispose()

    app = FastAPI(title="Karaoké LTN", lifespan=lifespan)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie="karaoke_session",
        same_site="lax",
        https_only=False,
        # 30 jours : le PC du kiosque (/screen) et la télécommande se connectent
        # une fois et on les oublie, plutôt que de ressaisir le mot de passe
        # chaque jour (décision du jalon 3).
        max_age=60 * 60 * 24 * 30,
    )

    api = FastAPI(title="Karaoké LTN API")
    api.include_router(health.router)
    api.include_router(admin.router)
    api.include_router(admin_agents.router)
    api.include_router(admin_announcements.router)
    api.include_router(admin_imports.router)
    api.include_router(admin_library.router)
    api.include_router(admin_settings.router)
    api.include_router(client.router)
    api.include_router(library.router)
    api.include_router(playback_routes.router)
    api.include_router(remote.router)
    api.include_router(remote_display.router)
    api.include_router(remote_evening.router)
    api.include_router(remote_queue.router)
    api.include_router(remote_requests.router)
    app.mount("/api", api)

    _mount_frontend(app, settings.static_dir)

    return app


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    index = static_dir / "index.html"
    if not index.exists():
        @app.get("/")
        def _missing_front() -> JSONResponse:
            return JSONResponse(
                {"detail": "Front non construit. Lancer le build Vite."},
                status_code=503,
            )
        return

    assets_dir = static_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str) -> FileResponse:
        return FileResponse(index)
