from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import create_db_engine, create_session_factory, initialise_schema
from app.lyrics_index import (
    backfill_lyrics_index,
    index_lyrics,
    lyrics_plain_text,
    search_lyrics,
    unindex_lyrics,
)
from app.models import SongPlay, Track, TrackSource, TrackStatus
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

LRC = "[ar:Édith Piaf]\n[00:01.00]Quand il me prend dans ses bras\n[00:05.50][01:05.50]Je vois la vie en rose\n"


@pytest.fixture
def session():
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    with create_session_factory(engine)() as db_session:
        yield db_session
    engine.dispose()


def make_track(session, title: str, *, status=TrackStatus.READY, lyrics_path=None) -> Track:
    track = Track(
        artist="Artiste",
        title=title,
        duration_seconds=180.0,
        vocal_path=f"{title}/vocal.opus",
        instrumental_path=f"{title}/instrumental.opus",
        lyrics_path=lyrics_path,
        status=status,
        source=TrackSource.SERVER_PIPELINE,
    )
    session.add(track)
    session.flush()
    return track


def found(session, q: str, **kwargs) -> list[str]:
    return [track.title for track in search_lyrics(session, q=q, limit=20, **kwargs)]


def test_plain_text_has_no_timestamps_nor_metadata():
    assert lyrics_plain_text(LRC) == (
        "quand il me prend dans ses bras je vois la vie en rose je vois la vie en rose"
    )


@pytest.mark.parametrize("query", ["cœur", "coeur", "j’ai", "j'ai", "l’âme", "l'ame"])
def test_search_ligatures_and_apostrophes(session, query):
    index_lyrics(session, make_track(session, "Cœur").id, "[00:01.00]J’ai mis mon cœur et l'âme")
    assert found(session, query) == ["Cœur"]


def test_backfill_rebuilds_an_index_from_an_older_version(session, tmp_path: Path):
    (tmp_path / "rose").mkdir()
    (tmp_path / "rose" / "lyrics.lrc").write_text("[00:01.00]Mon cœur", encoding="utf-8")
    track = make_track(session, "Rose", lyrics_path="rose/lyrics.lrc")
    # Index construit avant le sprint 2 : texte brut, sans `fold`, sans version.
    session.execute(
        text("INSERT INTO lyrics_fts (rowid, content) VALUES (:id, 'Mon cœur')"), {"id": track.id}
    )
    assert found(session, "coeur") == []

    assert backfill_lyrics_index(session, tmp_path) == 1
    assert backfill_lyrics_index(session, tmp_path) == 0
    assert found(session, "coeur") == ["Rose"]


def test_search_ignores_accents_and_case_and_requires_every_word(session):
    index_lyrics(session, make_track(session, "Rose").id, LRC)
    index_lyrics(session, make_track(session, "Autre").id, "[00:01.00]Été indien, la vie")

    assert found(session, "ETE") == ["Autre"]
    assert found(session, "vie") == ["Autre", "Rose"]
    assert found(session, "vie rose") == ["Rose"]
    assert found(session, "vie metallica") == []


def test_search_matches_word_prefixes(session):
    index_lyrics(session, make_track(session, "Rose").id, LRC)
    assert found(session, "pren") == ["Rose"]
    assert found(session, "rend") == []


@pytest.mark.parametrize("query", ["", "   ", "' \" * ( ) :", "AND", "NEAR(vie rose)"])
def test_search_survives_empty_or_operator_queries(session, query):
    index_lyrics(session, make_track(session, "Rose").id, LRC)
    search_lyrics(session, q=query, limit=20)


def test_search_orders_by_plays_and_excludes_statuses(session):
    rare = make_track(session, "A rare")
    popular = make_track(session, "B populaire")
    reported = make_track(session, "C signalée", status=TrackStatus.TO_CHECK)
    for track in (rare, popular, reported):
        index_lyrics(session, track.id, "[00:01.00]la vie")
    session.add(SongPlay(track_id=popular.id, artist="Artiste", title="B", singer_name="Kevin"))

    assert found(session, "vie") == ["B populaire", "A rare", "C signalée"]
    assert found(session, "vie", exclude_statuses=(TrackStatus.TO_CHECK,)) == [
        "B populaire",
        "A rare",
    ]


def test_reindex_replaces_and_unindex_removes(session):
    track = make_track(session, "Rose")
    index_lyrics(session, track.id, LRC)
    index_lyrics(session, track.id, "[00:01.00]Nouveau texte")
    assert found(session, "bras") == []
    assert found(session, "nouveau") == ["Rose"]

    index_lyrics(session, track.id, "sans horodatage")
    assert found(session, "nouveau") == []

    index_lyrics(session, track.id, LRC)
    unindex_lyrics(session, track.id)
    assert found(session, "bras") == []


def test_backfill_indexes_missing_tracks_once(session, tmp_path: Path):
    (tmp_path / "rose").mkdir()
    (tmp_path / "rose" / "lyrics.lrc").write_text(LRC, encoding="utf-8")
    make_track(session, "Rose", lyrics_path="rose/lyrics.lrc")
    make_track(session, "Fichier disparu", lyrics_path="absent/lyrics.lrc")
    make_track(session, "Sans paroles")

    assert backfill_lyrics_index(session, tmp_path) == 1
    assert backfill_lyrics_index(session, tmp_path) == 0
    assert found(session, "bras") == ["Rose"]


@pytest.fixture
def admin(client):
    assert client.post("/api/admin/login", json={"password": ADMIN_PASSWORD}).status_code == 200
    return client


def search_titles(client, q: str, url="/api/library/lyrics-search") -> list[str]:
    response = client.get(url, params={"q": q})
    assert response.status_code == 200
    return [track["title"] for track in response.json()]


def test_startup_backfills_the_index(client, make_track):
    """`make_track` écrit en base sans passer par les routes : seul le

    comblement du démarrage (second passage dans le cycle de vie) indexe ses paroles.
    """
    make_track(title="Piste", lyrics_bytes="[00:01.00]Ça plane pour moi".encode())
    with TestClient(client.app) as restarted:
        restarted.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
        assert search_titles(restarted, "plane") == ["Piste"]


def test_lyrics_search_requires_a_role(client):
    assert client.get("/api/library/lyrics-search", params={"q": "vie"}).status_code == 401


def test_lyrics_edit_and_track_deletion_keep_the_index_in_sync(admin, make_track):
    track = make_track(title="Piste", lyrics_bytes=None)
    admin.put(
        f"/api/admin/library/tracks/{track.id}/lyrics",
        json={"content": "[00:01.00]Je vole, je vole"},
    )
    assert search_titles(admin, "vole") == ["Piste"]

    assert admin.delete(f"/api/admin/library/tracks/{track.id}").status_code == 204
    assert search_titles(admin, "vole") == []


def test_client_lyrics_search_excludes_tracks_to_check(client, make_track):
    admin = TestClient(client.app)
    admin.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
    admin.put("/api/admin/settings", json={"autonomous_mode": True})
    remote = TestClient(client.app)
    remote.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    code = remote.post("/api/remote/evening/open", json={}).json()["session_code"]
    assert client.get("/api/client/lyrics-search", params={"q": "vie"}).status_code == 401
    client.post("/api/client/join", json={"code": code, "name": "Marie"})

    for title, status in (("Bonne", TrackStatus.READY), ("Signalée", TrackStatus.TO_CHECK)):
        track = make_track(title=title, status=status, lyrics_bytes=None)
        admin.put(
            f"/api/admin/library/tracks/{track.id}/lyrics",
            json={"content": "[00:01.00]La vie"},
        )

    assert search_titles(client, "vie", url="/api/client/lyrics-search") == ["Bonne"]
