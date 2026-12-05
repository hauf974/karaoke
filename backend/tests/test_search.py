from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.models import SongPlay, TrackStatus
from app.models.tracks import fold
from app.search import TIER_ARTIST, TIER_SPLIT, TIER_TITLE, match_tier, rank_tracks
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD


def fake(track_id: int, artist: str, title: str):
    return SimpleNamespace(
        id=track_id, artist_folded=fold(artist), title_folded=fold(title)
    )


class TestMatchTier:
    @pytest.mark.parametrize(
        "query, artist, title, expected",
        [
            ("cabrel mourir", "Francis Cabrel", "Je l'aime à mourir", TIER_SPLIT),
            ("mourir", "Mourir Band", "Mourir demain", TIER_TITLE),
            # « la » commence « lady » mais aussi le titre : aucun mot propre à l'artiste.
            ("la vie en rose", "Lady Gaga", "La Vie en rose", TIER_TITLE),
            ("lady rose", "Lady Gaga", "La Vie en rose", TIER_SPLIT),
            ("mour", "Francis Cabrel", "Je l'aime à mourir", TIER_TITLE),
            # Débuts de mot seulement : « ime » est dans « aime » sans le commencer.
            ("ime", "Francis Cabrel", "Je l'aime à mourir", None),
            ("aime mourir", "Francis Cabrel", "Je l'aime à mourir", TIER_TITLE),
            ("francis cabrel", "Francis Cabrel", "Petite Marie", TIER_ARTIST),
            ("cabrel metallica", "Francis Cabrel", "Petite Marie", None),
            ("", "Francis Cabrel", "Petite Marie", TIER_SPLIT),
        ],
    )
    def test_tiers(self, query, artist, title, expected):
        assert match_tier(fold(query).split(), fold(artist), fold(title)) == expected


class TestRankTracks:
    def test_split_then_title_then_artist(self):
        by_artist = fake(1, "Mourir Trio", "Chanson")
        by_title = fake(2, "Francis Cabrel", "Je l'aime à mourir")
        excluded = fake(3, "Édith Piaf", "La Vie en rose")
        assert rank_tracks([by_artist, excluded, by_title], ["mourir"], {}) == [
            by_title,
            by_artist,
        ]

    def test_ties_broken_by_plays_then_alphabetically(self):
        a = fake(1, "A", "Mourir un")
        b = fake(2, "B", "Mourir deux")
        c = fake(3, "C", "Mourir trois")
        assert rank_tracks([a, b, c], ["mourir"], {3: 2, 2: 2, 1: 1}) == [b, c, a]

    def test_no_terms_keeps_everything(self):
        a, b = fake(1, "A", "Un"), fake(2, "B", "Deux")
        assert rank_tracks([b, a], [], {}) == [a, b]


@pytest.fixture
def remote(client):
    assert client.post("/api/remote/login", json={"password": REMOTE_PASSWORD}).status_code == 200
    return client


def add_plays(client, track, count: int) -> None:
    with client.app.state.session_factory() as session:
        for _ in range(count):
            session.add(
                SongPlay(
                    track_id=track.id, artist=track.artist, title=track.title, singer_name="Kevin"
                )
            )
        session.commit()


def titles(response) -> list[str]:
    assert response.status_code == 200
    return [track["title"] for track in response.json()]


class TestRankedSearchRoute:
    def test_cabrel_mourir_puts_cabrel_first(self, remote, make_track):
        make_track("Mourir Trio", "Cabrel en fête")
        make_track("Inconnu", "Mourir pour Cabrel")
        make_track("Francis Cabrel", "Je l'aime à mourir")
        assert titles(remote.get("/api/library/tracks", params={"q": "cabrel mourir"}))[0] == (
            "Je l'aime à mourir"
        )

    def test_mourir_lists_titles_before_artists(self, remote, make_track):
        make_track("Mourir Trio", "Chanson")
        make_track("Francis Cabrel", "Je l'aime à mourir")
        make_track("Alain Souchon", "Mourir de rire")
        assert titles(remote.get("/api/library/tracks", params={"q": "mourir"})) == [
            "Mourir de rire",
            "Je l'aime à mourir",
            "Chanson",
        ]

    def test_most_sung_first_within_a_tier_and_limit_after_ranking(self, remote, make_track):
        make_track("A", "Mourir un")
        popular = make_track("Z", "Mourir deux")
        add_plays(remote, popular, 3)
        assert titles(
            remote.get("/api/library/tracks", params={"q": "mourir", "limit": 1})
        ) == ["Mourir deux"]

    def test_la_vie_en_rose_keeps_the_original_first(self, remote, make_track):
        make_track("Lady Gaga", "La Vie en rose")
        make_track("Édith Piaf", "La Vie en rose")
        results = remote.get("/api/library/tracks", params={"q": "la vie en rose"}).json()
        assert [track["artist"] for track in results] == ["Édith Piaf", "Lady Gaga"]

    @pytest.mark.parametrize(
        "query, expected",
        [
            ("cœur", {"Cœur de pirate", "Mon cœur"}),
            ("coeur", {"Cœur de pirate", "Mon cœur"}),
            # « j » et « ai » commencent aussi « je » et « aime » : débuts de mot.
            ("j’ai", {"J'ai demandé à la lune", "J’ai pas vingt ans", "Je l’aime à mourir"}),
            ("l’âme", {"L'âme des poètes", "L’Âme sœur"}),
            ("je l’aime", {"Je l’aime à mourir"}),
            ("je l'aime", {"Je l’aime à mourir"}),
        ],
    )
    def test_ligatures_and_apostrophes_on_title_and_artist(
        self, remote, make_track, query, expected
    ):
        # Moitié dans le titre, moitié dans l'artiste ; apostrophes droites et typographiques.
        make_track("Cœur de pirate", "Comme des enfants")
        make_track("Inconnu", "Mon cœur")
        make_track("Indochine", "J'ai demandé à la lune")
        make_track("J’ai pas vingt ans", "Chanson")
        make_track("Charles Trenet", "L'âme des poètes")
        make_track("L’Âme sœur", "Chanson")
        make_track("Francis Cabrel", "Je l’aime à mourir")
        results = remote.get("/api/library/tracks", params={"q": query}).json()
        found = {
            track["artist"] if track["title"] in ("Chanson", "Comme des enfants") else track["title"]
            for track in results
        }
        assert found == expected


class TestMostPlayedRoute:
    def test_requires_a_role(self, client):
        assert client.get("/api/library/most-played").status_code == 401

    def test_orders_by_plays_and_skips_never_sung(self, remote, make_track):
        once = make_track("B", "Une fois")
        twice = make_track("A", "Deux fois")
        tied = make_track("A", "Aussi une fois")
        make_track("C", "Jamais")
        add_plays(remote, once, 1)
        add_plays(remote, twice, 2)
        add_plays(remote, tied, 1)

        assert titles(remote.get("/api/library/most-played")) == [
            "Deux fois",
            "Aussi une fois",
            "Une fois",
        ]
        assert titles(remote.get("/api/library/most-played", params={"limit": 1})) == [
            "Deux fois"
        ]
        assert remote.get("/api/library/most-played", params={"limit": 0}).status_code == 422


class TestClientMostPlayed:
    def test_excludes_tracks_to_check(self, client, make_track):
        admin = TestClient(client.app)
        admin.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
        admin.put("/api/admin/settings", json={"autonomous_mode": True})
        remote = TestClient(client.app)
        remote.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
        code = remote.post("/api/remote/evening/open", json={}).json()["session_code"]
        assert client.post("/api/client/join", json={"code": code, "name": "Marie"}).status_code == 201

        good = make_track("A", "Bonne")
        reported = make_track("B", "Signalée", status=TrackStatus.TO_CHECK)
        add_plays(client, good, 1)
        add_plays(client, reported, 5)
        assert titles(client.get("/api/client/most-played")) == ["Bonne"]

    def test_requires_registration(self, client):
        assert client.get("/api/client/most-played").status_code == 403
