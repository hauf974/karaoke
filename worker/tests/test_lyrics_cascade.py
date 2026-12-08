import time

import pytest

from worker.pipeline import lyrics
from worker.pipeline.lyrics import (
    ElrcLine,
    LyricsError,
    TimedWord,
    find_lyrics,
)

LRC = "[00:10.00] Première ligne\n[00:20.00] Deuxième ligne\n[00:30.00] Troisième ligne\n"
ELRC = (
    "[00:10.00] <00:10.00> Première <00:10.60> ligne <00:11.50>\n"
    "[00:20.00] <00:20.00> Deuxième <00:20.70> ligne\n"
    "[00:30.00] <00:30.00> Troisième <00:30.50> ligne\n"
)
PLAIN = "[Refrain]\nPremière ligne\n\nDeuxième ligne\n(x2)\nTroisième ligne\n"


def no_other_source(*args, **options):
    return None


def cascade(httpserver, duration=200.0, other=no_other_source, providers=lyrics.OTHER_PROVIDERS):
    return find_lyrics("Artiste", "Titre", duration, base_url=httpserver.url_for(""),
                       other_search=other, providers=providers)


def lrclib_entry(**fields):
    entry = {"id": fields.pop("id", 1), "duration": 200, "syncedLyrics": None, "plainLyrics": None}
    entry.update(fields)
    return entry


# --------------------------------------------------------------------------- outils .lrc

def test_lrc_lines_skip_metadata_and_untimed_lines():
    text = "[ar:Artiste]\nsans balise\n[00:02.50][00:40.00] Refrain\n[00:01.00] Début"
    assert lyrics.lrc_lines(text) == [(1.0, "Début"), (2.5, "Refrain"), (40.0, "Refrain")]


def test_is_lrc_needs_three_timed_lines():
    assert lyrics.is_lrc(LRC)
    assert not lyrics.is_lrc("[00:01.00] a\n[00:02.00] b")


def test_build_lrc_and_format_time():
    assert lyrics.format_time(75.456) == "01:15.46"
    assert lyrics.format_time(-3) == "00:00.00"
    assert lyrics.build_lrc([(1.0, "a"), (61.5, "b")]) == "[00:01.00]a\n[01:01.50]b\n"


class TestNormalizeLrc:
    def test_returns_clean_text(self):
        assert lyrics.normalize_lrc("﻿" + LRC.replace("\n", "\r\n"), 200) == LRC

    def test_rejects_too_few_lines(self):
        with pytest.raises(LyricsError):
            lyrics.normalize_lrc("[00:01.00] seule", 200)

    def test_rejects_a_lrc_starting_after_the_end(self):
        with pytest.raises(LyricsError):
            lyrics.normalize_lrc(LRC, 5)

    def test_rejects_a_lrc_of_a_longer_version(self):
        with pytest.raises(LyricsError):
            lyrics.normalize_lrc(LRC + "[05:00.00] Fin tardive\n", 200)


def test_clean_plain_text_drops_sections_and_empty_lines():
    assert lyrics.clean_plain_text(PLAIN) == ["Première ligne", "Deuxième ligne", "Troisième ligne"]
    assert lyrics.clean_plain_text("[00:01.00] <00:01.00> Mot  à <00:02.00> mot") == ["Mot à mot"]


# --------------------------------------------------------------------------- eLRC

def test_is_elrc():
    assert lyrics.is_elrc(ELRC)
    assert not lyrics.is_elrc(LRC)


def test_parse_elrc_gives_word_timings():
    lines = lyrics.parse_elrc(ELRC)
    assert lines[0] == ElrcLine(10.0, "Première ligne", (TimedWord("Première", 10.0, 10.6),
                                                        TimedWord("ligne", 10.6, 11.5)))
    # Sans balise finale, le dernier mot dure au plus une seconde, ou s'arrête à la ligne suivante.
    assert lines[1].words[-1] == TimedWord("ligne", 20.7, 21.7)
    assert lines[2].words[-1].end == pytest.approx(31.5)


def test_parse_elrc_keeps_only_lines_with_text():
    assert lyrics.parse_elrc("[00:01.00] <00:01.00>\n[ar:x]\n[00:02.00] <00:02.00> mot") == [
        ElrcLine(2.0, "mot", (TimedWord("mot", 2.0, 3.0),))
    ]


def test_elrc_to_lrc_removes_word_tags():
    assert lyrics.elrc_to_lrc(lyrics.parse_elrc(ELRC)) == (
        "[00:10.00]Première ligne\n[00:20.00]Deuxième ligne\n[00:30.00]Troisième ligne\n"
    )


# --------------------------------------------------------------------------- recherches

def test_without_copies_and_by_duration():
    candidates = [
        {"lrc": "A", "gap": 5, "lines": 3},
        {"lrc": "a ", "gap": 5, "lines": 3},
        {"lrc": "B", "gap": -1, "lines": 3},
        {"lrc": "C", "gap": None, "lines": 9},
    ]
    unique = lyrics.without_copies(candidates)
    assert [c["copies"] for c in unique] == [2, 1, 1]
    assert [c["lrc"] for c in lyrics.by_duration(unique)] == ["B", "A", "C"]


def test_lrclib_search_sorts_by_duration_and_collects_plain_text(httpserver):
    httpserver.expect_request("/api/search").respond_with_json([
        lrclib_entry(id=1, duration=260, syncedLyrics=LRC),
        lrclib_entry(id=2, duration=201, syncedLyrics=LRC.replace("Première", "Autre")),
        lrclib_entry(id=3, duration=200, plainLyrics="Texte brut"),
        lrclib_entry(id=4, duration=200, instrumental=True, syncedLyrics=LRC),
    ])
    synced, plain = lyrics.lrclib_search("Artiste", "Titre", 200, base_url=httpserver.url_for(""))
    assert [c["gap"] for c in synced] == [1, 60]
    assert plain == ["Texte brut"]


def test_has_exact_synced_lyrics(httpserver):
    httpserver.expect_request("/api/get", query_string={"artist_name": "A", "track_name": "T", "duration": "200"}
                              ).respond_with_json({"syncedLyrics": LRC})
    httpserver.expect_request("/api/get").respond_with_json({}, status=404)
    url = httpserver.url_for("")
    assert lyrics.has_exact_synced_lyrics("A", "T", 200, base_url=url) is True
    assert lyrics.has_exact_synced_lyrics("A", "T", 210, base_url=url) is False


def test_call_with_timeout():
    assert lyrics.call_with_timeout(lambda x: x * 2, 1, 21) == 42
    with pytest.raises(TimeoutError):
        lyrics.call_with_timeout(time.sleep, 0.05, 0.5)


def test_search_other_source_never_raises():
    def broken(*args, **options):
        raise ConnectionError("site en panne")

    assert lyrics.search_other_source("A", "T", "NetEase", broken) is None
    assert lyrics.search_other_source("A", "T", "NetEase", lambda *a, **o: "  ") is None
    seen = []
    assert lyrics.search_other_source("A", "T", "Musixmatch",
                                      lambda term, provider, **o: seen.append((term, provider, o)) or " ok ",
                                      enhanced=True) == "ok"
    assert seen == [("T A", "Musixmatch", {"enhanced": True})]


def test_syncedlyrics_search_is_skipped_without_the_module(monkeypatch):
    monkeypatch.setattr(lyrics, "module_present", lambda name: False)
    assert lyrics.search_other_source("A", "T", "NetEase") is None


def test_syncedlyrics_search_passes_the_provider(monkeypatch):
    import sys
    import types

    seen = {}
    fake = types.SimpleNamespace(search=lambda term, providers, **o: seen.update(term=term, providers=providers, **o) or LRC)
    monkeypatch.setitem(sys.modules, "syncedlyrics", fake)
    assert lyrics.syncedlyrics_search("T A", "NetEase", plain_only=False) == LRC
    assert seen == {"term": "T A", "providers": ["NetEase"], "plain_only": False}


def test_acceptable_lrc():
    assert lyrics.acceptable_lrc(LRC, 200) == LRC
    assert lyrics.acceptable_lrc("rien", 200) is None


# --------------------------------------------------------------------------- cascade

def test_cascade_prefers_elrc_from_lrclib(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({"syncedLyrics": ELRC})
    found = cascade(httpserver)
    assert (found.kind, found.source) == ("elrc", "lrclib_elrc")
    assert found.lrc.startswith("[00:10.00]Première ligne") and len(found.elrc) == 3


def test_cascade_takes_musixmatch_elrc_before_line_synced_lrclib(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({"syncedLyrics": LRC})
    calls = []

    def other(term, provider, **options):
        calls.append((provider, options))
        return ELRC if options.get("enhanced") else None

    found = cascade(httpserver, other=other)
    assert (found.kind, found.source) == ("elrc", "musixmatch_elrc")
    assert calls == [("Musixmatch", {"enhanced": True})]


def test_cascade_takes_exact_lrclib(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({"syncedLyrics": LRC, "plainLyrics": "x"})
    found = cascade(httpserver)
    assert (found.kind, found.source, found.lrc) == ("synced", "lrclib", LRC)


def test_cascade_widens_to_lrclib_search(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({}, status=404)
    httpserver.expect_request("/api/search").respond_with_json([
        lrclib_entry(id=1, duration=260, syncedLyrics=LRC.replace("Première", "Longue")),
        lrclib_entry(id=2, duration=202, syncedLyrics=LRC),
    ])
    found = cascade(httpserver)
    assert (found.kind, found.source, found.lrc) == ("synced", "lrclib_search", LRC)


def test_cascade_tries_other_sites_when_lrclib_has_nothing(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({}, status=404)
    httpserver.expect_request("/api/search").respond_with_json([])
    tried = []

    def other(term, provider, **options):
        tried.append(provider)
        return LRC if provider == "Megalobiz" else None

    found = cascade(httpserver, other=other)
    assert (found.kind, found.source) == ("synced", "megalobiz")
    assert tried == ["Musixmatch", "NetEase", "Megalobiz"]


def test_cascade_falls_back_to_plain_text(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({"plainLyrics": PLAIN})
    httpserver.expect_request("/api/search").respond_with_json([])
    found = cascade(httpserver)
    assert (found.kind, found.source) == ("plain", "lrclib_plain")
    assert found.plain == "Première ligne\nDeuxième ligne\nTroisième ligne\n"


def test_cascade_keeps_the_text_of_another_version_for_alignment(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({}, status=404)
    httpserver.expect_request("/api/search").respond_with_json([
        lrclib_entry(id=1, duration=300, syncedLyrics=LRC),
    ])
    found = cascade(httpserver)
    assert (found.kind, found.source) == ("plain", "lrclib_other_version")
    assert found.plain.splitlines() == ["Première ligne", "Deuxième ligne", "Troisième ligne"]


def test_cascade_survives_lrclib_outage(httpserver):
    httpserver.expect_request("/api/get").respond_with_data("panne", status=503)
    httpserver.expect_request("/api/search").respond_with_data("panne", status=503)
    found = cascade(httpserver, other=lambda term, provider, **o: PLAIN if provider == "NetEase" else None)
    assert (found.kind, found.source) == ("plain", "netease_plain")


def test_cascade_reports_nothing(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({}, status=404)
    httpserver.expect_request("/api/search").respond_with_json([])
    assert cascade(httpserver).kind == "none"


def test_cascade_stops_on_instrumental(httpserver):
    httpserver.expect_request("/api/get").respond_with_json({"instrumental": True})
    assert cascade(httpserver, other=lambda *a, **o: LRC).kind == "none"


# --------------------------------------------------------------------------- décalage et format des balises

def test_format_time_rounds_before_splitting():
    assert lyrics.format_time(59.999) == "01:00.00"


class TestNormalizeLrcOffsetAndFormat:
    def test_offset_is_applied_to_the_stamps_and_removed(self):
        text = "[offset:+500]\n[00:10.00] a\n[00:20.00] b\n[00:00.30] c\n"
        # Convention du serveur : temps affiché = balise moins décalage, borné à 0.
        assert lyrics.normalize_lrc(text, 200) == "[00:09.50] a\n[00:19.50] b\n[00:00.00] c\n"

    def test_negative_offset_advances_the_stamps(self):
        text = "[00:10.00] a\n[offset:-1500]\n[00:20.00] b\n[00:30.00] c\n"
        assert lyrics.normalize_lrc(text, 200) == "[00:11.50] a\n[00:21.50] b\n[00:31.50] c\n"

    def test_alternative_stamp_formats_are_rewritten_for_the_server(self):
        text = "[00:12:50] a\n[0:20] b\n[100:00.00] trop tard\n[00:30.5] c\n"
        assert lyrics.normalize_lrc(text) == "[00:12.50] a\n[00:20.00] b\n[00:30.50] c\n"

    def test_a_line_beyond_99_minutes_is_dropped_even_with_an_offset(self):
        text = "[00:01.00] a\n[00:02.00] b\n[00:03.00] c\n[99:59.99] limite\n[100:00.00] hors\n"
        assert lyrics.normalize_lrc(text) == "[00:01.00] a\n[00:02.00] b\n[00:03.00] c\n[99:59.99] limite\n"

    def test_the_result_is_read_identically_by_the_server(self):
        import re

        written = lyrics.normalize_lrc("[offset:250]\n[00:12:50] a\n[00:20.00] b\n[00:30.00] c\n")
        # Seul format lu par le serveur (`_TIMESTAMP` de backend/app/lyrics.py), et plus aucun décalage.
        server = re.compile(r"\[(\d{1,2}):(\d{2}(?:\.\d{1,3})?)\]")
        assert "offset" not in written
        assert [m.group(0) for m in server.finditer(written)] == ["[00:12.25]", "[00:19.75]", "[00:29.75]"]


class TestElrcOffsetAndOrder:
    UNSORTED = (
        "[offset:1000]\n"
        "[00:20.00] <00:20.00> Deux <00:20.50> bis\n"
        "[00:10.00] <00:10.00> Un <00:10.50> mot <00:11.00>\n"
        "[00:30.00] <00:30.00> Trois\n"
    )

    def test_lines_are_sorted_and_shifted_by_the_offset(self):
        lines = lyrics.parse_elrc(self.UNSORTED)
        assert [line.time for line in lines] == [9.0, 19.0, 29.0]
        assert lines[0].words == (TimedWord("Un", 9.0, 9.5), TimedWord("mot", 9.5, 10.0))
        assert lines[1].words[0].start == 19.0

    def test_the_lrc_made_from_an_elrc_has_no_offset_and_is_sorted(self):
        lrc = lyrics.elrc_to_lrc(lyrics.parse_elrc(self.UNSORTED))
        assert lrc == "[00:09.00]Un mot\n[00:19.00]Deux bis\n[00:29.00]Trois\n"

    def test_elrc_to_lrc_sorts_stably(self):
        lines = [ElrcLine(5.0, "b", ()), ElrcLine(1.0, "a", ()), ElrcLine(5.0, "c", ())]
        assert lyrics.elrc_to_lrc(lines) == "[00:01.00]a\n[00:05.00]b\n[00:05.00]c\n"
