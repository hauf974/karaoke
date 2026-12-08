import pytest

from worker.pipeline import version_choice as vc
from worker.pipeline.version_choice import Candidate, VersionSearchError


def ytm(title="Je l'aime à mourir", artist="Francis Cabrel", duration=275, album="Les Chemins de traverse",
        url="https://www.youtube.com/watch?v=a"):
    return Candidate(url=url, artist=artist, title=title, album=album, duration=duration, source="ytm")


def yt(title, channel="Francis Cabrel", duration=275, url="https://www.youtube.com/watch?v=b", source="yt"):
    return Candidate(url=url, artist=channel, title=title, duration=duration, source=source)


class TestNormalizeText:
    def test_folds_accents_case_and_punctuation(self):
        assert vc.normalize_text("Je l'aime À MOURIR !") == "je l aime a mourir"

    def test_drops_featuring_and_the(self):
        assert vc.normalize_text("The Weeknd feat. Daft Punk") == "weeknd daft punk"


def test_count_phrase_matches_whole_words_only():
    assert vc.count_phrase("live and let die", "live") == 1
    assert vc.count_phrase("alive", "live") == 0
    assert vc.count_phrase("club mix club mix", "club mix") == 2


def test_variant_categories():
    assert vc.variant_categories("song live remix") == {"live", "remix"}
    assert vc.variant_categories("song") == set()


class TestParseRequest:
    def test_plain_title_has_no_variant(self):
        assert vc.parse_request("Je l'aime à mourir") == ("Je l'aime à mourir", set())

    def test_variant_in_parentheses(self):
        assert vc.parse_request("La Vie en rose (live)") == ("La Vie en rose", {"live"})

    def test_variant_as_last_word(self):
        assert vc.parse_request("La Vie en rose remix") == ("La Vie en rose", {"remix"})

    def test_variant_after_a_dash(self):
        assert vc.parse_request("Hallelujah - acoustic version")[1] == {"acoustique"}

    def test_variant_word_at_the_start_is_part_of_the_title(self):
        assert vc.parse_request("Live and Let Die") == ("Live and Let Die", set())


def test_candidate_variants_ignore_words_of_the_requested_name():
    candidate = ytm(title="Live and Let Die")
    assert vc.candidate_variants("Wings", "Live and Let Die", candidate) == set()
    assert vc.candidate_variants("Wings", "Live and Let Die", ytm(title="Live and Let Die (Live)")) == {"live"}


def test_candidate_variants_read_live_albums():
    candidate = ytm(title="Je l'aime à mourir", album="Cabrel Live")
    assert vc.candidate_variants("Francis Cabrel", "Je l'aime à mourir", candidate) == {"live"}


def test_simplified_title_drops_decorations():
    assert vc.simplified_title("Song (Remastered)").strip() == "Song"
    assert vc.simplified_title("Song - Remastered 2011").strip() == "Song"


def test_similarity_and_coverage():
    assert vc.similarity("Don't Stop Me Now", "now me stop DON'T") == 1.0
    assert 0.5 < vc.similarity("Don't Stop Me Now", "Dont stop me now") < 1.0
    assert vc.similarity("", "x") == 0.0
    assert vc.coverage("Francis Cabrel", "Cabrel") == 0.5
    assert vc.coverage("", "x") == 0.0


class TestSourceQuality:
    def test_official_audio_gets_a_bonus(self):
        quality, defects = vc.source_quality("Queen", "Don't Stop Me Now",
                                             yt("Queen - Don't Stop Me Now (Official Audio)", "Queen"))
        assert quality == pytest.approx(0.17) and defects == []

    def test_clip_gets_a_malus(self):
        quality, _ = vc.source_quality("Queen", "Don't Stop Me Now",
                                       yt("Queen - Don't Stop Me Now (Official Video)", "Some channel"))
        assert quality == pytest.approx(-0.12)

    def test_tv_archive_is_a_defect(self):
        quality, defects = vc.source_quality("Francis Cabrel", "Je l'aime à mourir",
                                             yt("Francis Cabrel - Je l'aime à mourir (archive INA)", "INA Chansons"))
        assert quality < 0 and defects and "ina" in defects[0]

    def test_a_word_of_the_requested_name_is_not_penalised(self):
        _, defects = vc.source_quality("Ina", "Chanson", yt("Ina - Chanson", "Ina"))
        assert defects == []


class TestEvaluate:
    def test_album_version_is_ok(self):
        candidate = vc.evaluate("Francis Cabrel", "Je l'aime à mourir", ytm())
        assert candidate.status == "ok" and candidate.remark == ""
        assert candidate.score > 1.0

    @pytest.mark.parametrize("duration", [0, 119, 481])
    def test_duration_outside_two_to_eight_minutes(self, duration):
        candidate = vc.evaluate("Francis Cabrel", "Je l'aime à mourir", ytm(duration=duration))
        assert candidate.status == "to_check"

    def test_live_not_requested(self):
        candidate = vc.evaluate("Francis Cabrel", "Je l'aime à mourir", ytm(title="Je l'aime à mourir (Live)"))
        assert candidate.status == "to_check" and "version live non demandée" in candidate.remark

    def test_live_requested_and_found(self):
        candidate = vc.evaluate("Édith Piaf", "La Vie en rose live",
                                ytm(title="La Vie en rose (Live)", artist="Édith Piaf", album="Olympia"))
        assert candidate.status == "ok"

    def test_live_requested_but_not_found(self):
        candidate = vc.evaluate("Édith Piaf", "La Vie en rose live",
                                ytm(title="La Vie en rose", artist="Édith Piaf"))
        assert "version live demandée mais non trouvée" in candidate.remark

    def test_other_artist(self):
        candidate = vc.evaluate("Francis Cabrel", "Je l'aime à mourir", ytm(artist="Kids United"))
        assert "artiste différent" in candidate.remark

    def test_plain_video_must_name_artist_and_title(self):
        good = vc.evaluate("Queen", "Don't Stop Me Now", yt("Queen - Don't Stop Me Now (Official Audio)", "Queen"))
        bad = vc.evaluate("Queen", "Don't Stop Me Now", yt("Best of the 70s", "Queen"))
        assert good.status == "ok"
        assert "titre absent du nom de la vidéo" in bad.remark


class FakeYTMusic:
    results: list = []
    calls: list = []

    def search(self, query, **options):
        type(self).calls.append((query, options))
        return self.results


def test_search_ytmusic_builds_candidates():
    FakeYTMusic.calls = []
    FakeYTMusic.results = [
        {"videoId": "abc", "title": "Don't Stop Me Now", "artists": [{"name": "Queen"}],
         "album": {"name": "Jazz"}, "duration_seconds": 209},
        {"videoId": None, "title": "Sans identifiant"},
    ]
    candidates = vc.search_ytmusic("Queen", "Don't Stop Me Now", client_factory=FakeYTMusic)
    assert candidates == [Candidate("https://www.youtube.com/watch?v=abc", "Queen", "Don't Stop Me Now",
                                    "Jazz", 209, "ytm")]
    assert FakeYTMusic.calls[0][1]["filter"] == "songs"


def test_search_youtube_runs_two_audio_searches_and_deduplicates():
    queries = []

    def flat_search(query):
        queries.append(query)
        return {"entries": [
            {"id": "x1", "title": "Queen - Don't Stop Me Now", "channel": "Queen - Topic", "duration": 210},
            {"id": "x2", "title": "Don't Stop Me Now (Official Video)", "uploader": "Queen Official", "duration": 215},
            None,
        ]}

    candidates = vc.search_youtube("Queen", "Don't Stop Me Now", flat_search=flat_search)
    assert queries == ["Queen Don't Stop Me Now audio officiel", "Queen Don't Stop Me Now topic"]
    assert [(c.source, c.artist) for c in candidates] == [("topic", "Queen"), ("yt", "Queen Official")]


def test_search_youtube_raises_when_every_search_fails():
    def broken(_query):
        raise RuntimeError("réseau coupé")

    with pytest.raises(VersionSearchError):
        vc.search_youtube("A", "T", flat_search=broken)


def test_youtube_flat_search_uses_yt_dlp_without_download(monkeypatch):
    seen = {}

    class FakeYoutubeDL:
        def __init__(self, options):
            seen["options"] = options

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, query, download):
            seen["call"] = (query, download)
            return {"entries": []}

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)
    assert vc.youtube_flat_search("Queen") == {"entries": []}
    assert seen["call"] == ("ytsearch8:Queen", False)
    assert seen["options"]["extract_flat"] == "in_playlist"


class TestRankedCandidates:
    def test_youtube_music_first_without_fallback_when_one_is_ok(self):
        fallback = []
        ranked = vc.ranked_candidates(
            "Francis Cabrel", "Je l'aime à mourir",
            ytmusic=lambda a, t: [ytm(title="Je l'aime à mourir (Live)", url="u1"), ytm(url="u2")],
            youtube=lambda a, t: fallback.append(1) or [],
        )
        assert [c.url for c in ranked] == ["u2", "u1"]
        assert fallback == []

    def test_falls_back_to_youtube_when_nothing_conforms(self):
        ranked = vc.ranked_candidates(
            "Francis Cabrel", "Je l'aime à mourir",
            ytmusic=lambda a, t: [ytm(duration=30, url="court")],
            youtube=lambda a, t: [yt("Francis Cabrel - Je l'aime à mourir (Audio officiel)", url="bon")],
        )
        assert ranked[0].url == "bon" and ranked[0].status == "ok"

    def test_survives_a_broken_youtube_music(self):
        def broken(a, t):
            raise RuntimeError("API changée")

        ranked = vc.ranked_candidates(
            "Francis Cabrel", "Je l'aime à mourir", ytmusic=broken,
            youtube=lambda a, t: [yt("Francis Cabrel - Je l'aime à mourir", url="ok")],
        )
        assert ranked[0].url == "ok"

    def test_raises_when_nothing_at_all(self):
        with pytest.raises(VersionSearchError):
            vc.ranked_candidates("A", "T", ytmusic=lambda a, t: [], youtube=lambda a, t: [])


class TestChooseVersion:
    def ranked(self, *candidates):
        return lambda a, t: list(candidates)

    def test_prefers_a_conforming_version_with_synced_lyrics(self):
        first, second = ytm(url="u1", duration=280), ytm(url="u2", duration=275)
        chosen = vc.choose_version("A", "T", has_synced_lyrics=lambda a, t, d: d == 275,
                                   rank=self.ranked(first, second))
        assert chosen.url == "u2"

    def test_keeps_the_best_when_no_lyrics_anywhere(self):
        chosen = vc.choose_version("A", "T", has_synced_lyrics=lambda a, t, d: False,
                                   rank=self.ranked(ytm(url="u1"), ytm(url="u2")))
        assert chosen.url == "u1"

    def test_returns_the_best_non_conforming_one(self):
        bad = ytm(url="u1")
        bad.status = "to_check"
        assert vc.choose_version("A", "T", has_synced_lyrics=lambda *a: True, rank=self.ranked(bad)).url == "u1"

    def test_lrclib_failure_falls_back_to_ranking(self):
        def broken(*args):
            raise RuntimeError("LRCLIB en panne")

        chosen = vc.choose_version("A", "T", has_synced_lyrics=broken,
                                   rank=self.ranked(ytm(url="u1"), ytm(url="u2")))
        assert chosen.url == "u1"


def test_search_without_any_result_is_sent_to_check():
    from worker.pipeline.reliability import ReliabilityCheckFailed

    with pytest.raises(ReliabilityCheckFailed, match="aucun résultat de recherche pour cette demande"):
        vc.choose_version("A", "T", rank=lambda a, t: vc.ranked_candidates(
            a, t, ytmusic=lambda *_: [], youtube=lambda *_: []))
    assert issubclass(VersionSearchError, ReliabilityCheckFailed)
