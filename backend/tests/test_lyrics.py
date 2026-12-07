from app.lyrics import parse_lrc


def test_parses_basic_timestamp_formats():
    raw = (
        "[00:12]Sans décimales\n"
        "[00:13.5]Une décimale\n"
        "[00:14.50]Deux décimales\n"
        "[00:15.500]Trois décimales\n"
    )
    lines = parse_lrc(raw)
    assert [line.time for line in lines] == [12.0, 13.5, 14.5, 15.5]
    assert [line.text for line in lines] == [
        "Sans décimales", "Une décimale", "Deux décimales", "Trois décimales",
    ]


def test_repeated_timestamps_on_one_line_produce_several_entries():
    lines = parse_lrc("[00:12.00][00:45.00]Refrain\n")
    assert [(line.time, line.text) for line in lines] == [(12.0, "Refrain"), (45.0, "Refrain")]


def test_metadata_tags_are_ignored():
    raw = (
        "[ar:Artiste]\n[ti:Titre]\n[al:Album]\n[by:Qui]\n[length:03:30]\n"
        "[00:01.00]Première ligne\n"
    )
    lines = parse_lrc(raw)
    assert [line.text for line in lines] == ["Première ligne"]


def test_offset_tag_retarde_toutes_les_lignes():
    lines = parse_lrc("[offset:500]\n[00:10.00]Avec retard\n")
    assert lines[0].time == 9.5  # retardé de 500 ms : l'offset est retiré du temps lu


def test_offset_negatif_avance_les_lignes():
    lines = parse_lrc("[offset:-200]\n[00:10.00]Avancé\n")
    assert lines[0].time == 10.2


def test_offset_ne_produit_jamais_un_temps_negatif():
    lines = parse_lrc("[offset:5000]\n[00:01.00]Trop tôt\n")
    assert lines[0].time == 0.0


def test_empty_lines_are_preserved():
    raw = "[00:02.00]Premier couplet\n[00:12.00]\n[00:25.00]Deuxième couplet\n"
    lines = parse_lrc(raw)
    assert [(line.time, line.text) for line in lines] == [
        (2.0, "Premier couplet"), (12.0, ""), (25.0, "Deuxième couplet"),
    ]


def test_non_timestamped_line_is_ignored():
    raw = "Une ligne sans horodatage\n[00:01.00]Ligne valide\n"
    lines = parse_lrc(raw)
    assert [line.text for line in lines] == ["Ligne valide"]


def test_lines_are_sorted_by_increasing_time():
    lines = parse_lrc("[00:30.00]Plus tard\n[00:05.00]Plus tôt\n")
    assert [line.time for line in lines] == [5.0, 30.0]


def test_empty_input_returns_no_lines():
    assert parse_lrc("") == []


# --- Minutage au mot facultatif (words.json) ---------------------------------

import json  # noqa: E402

from app.lyrics import WORDS_FILE_NAME, lyrics_fingerprint, load_word_timings  # noqa: E402

LRC = "[00:10.00]Bonjour tout le monde\n[00:14.00]\n[00:20.00]Au revoir\n"


def words_document(raw=LRC, **changes):
    """Un `words.json` valable pour `LRC` : la ligne vide n'y figure pas."""
    document = {
        "version": 1,
        "lrc": lyrics_fingerprint(raw),
        "audio": "voix",
        "modele": "small",
        "langue": "fr",
        "resume": {"niveau": "ok"},
        "lignes": [
            {
                "t": 10.0,
                "txt": "Bonjour tout le monde",
                "mots": [
                    {"m": "Bonjour", "d": 10.1, "f": 10.6},
                    {"m": "tout", "d": 10.7, "f": 11.0},
                    {"m": "le", "d": 11.1, "f": 11.3},
                    {"m": "monde", "d": 11.4, "f": 12.0},
                ],
                "ecart": 0.1,
            },
            {"t": 20.0, "txt": "Au revoir", "mots": [], "ecart": 0.0},
        ],
    }
    document.update(changes)
    return document


def write_words(tmp_path, document):
    path = tmp_path / WORDS_FILE_NAME
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_fingerprint_ignores_bom_and_windows_line_endings():
    assert lyrics_fingerprint("﻿A\r\nB\r\n") == lyrics_fingerprint("A\nB")
    assert len(lyrics_fingerprint("A")) == 16
    assert lyrics_fingerprint("A") != lyrics_fingerprint("B")


def test_word_timings_attached_to_matching_lines(tmp_path):
    lines = parse_lrc(LRC)
    timings = load_word_timings(LRC, write_words(tmp_path, words_document()), lines)
    assert timings is not None
    assert len(timings) == len(lines)
    assert [w.text for w in timings[0]] == ["Bonjour", "tout", "le", "monde"]
    assert (timings[0][0].start, timings[0][0].end) == (10.1, 10.6)
    assert timings[1] is None  # ligne vide
    assert timings[2] is None  # `mots` vide : remplissage de ligne


def test_missing_or_unreadable_file_gives_nothing(tmp_path):
    lines = parse_lrc(LRC)
    assert load_word_timings(LRC, tmp_path / WORDS_FILE_NAME, lines) is None
    (tmp_path / WORDS_FILE_NAME).write_text("pas du json", encoding="utf-8")
    assert load_word_timings(LRC, tmp_path / WORDS_FILE_NAME, lines) is None
    (tmp_path / WORDS_FILE_NAME).write_text("[1, 2]", encoding="utf-8")
    assert load_word_timings(LRC, tmp_path / WORDS_FILE_NAME, lines) is None


def test_fingerprint_mismatch_gives_nothing(tmp_path):
    lines = parse_lrc(LRC)
    path = write_words(tmp_path, words_document(lrc="0123456789abcdef"))
    assert load_word_timings(LRC, path, lines) is None


def test_unknown_version_gives_nothing(tmp_path):
    lines = parse_lrc(LRC)
    assert load_word_timings(LRC, write_words(tmp_path, words_document(version=2)), lines) is None


def test_different_line_count_gives_nothing(tmp_path):
    lines = parse_lrc(LRC)
    document = words_document()
    document["lignes"].pop()
    assert load_word_timings(LRC, write_words(tmp_path, document), lines) is None


def test_different_line_text_gives_nothing(tmp_path):
    lines = parse_lrc(LRC)
    document = words_document()
    document["lignes"][1]["txt"] = "Au revoir tout le monde"
    assert load_word_timings(LRC, write_words(tmp_path, document), lines) is None


def test_whitespace_differences_in_line_text_are_tolerated(tmp_path):
    lines = parse_lrc(LRC)
    document = words_document()
    document["lignes"][0]["txt"] = "  Bonjour   tout le monde "
    assert load_word_timings(LRC, write_words(tmp_path, document), lines) is not None


def test_invalid_words_of_one_line_fall_back_to_line_fill(tmp_path):
    lines = parse_lrc(LRC)
    document = words_document()
    document["lignes"][0]["mots"][1] = {"m": "tout", "d": 11.0, "f": 10.7}  # fin avant début
    document["lignes"][1]["mots"] = [{"m": "Au", "d": 20.1, "f": 20.3}]
    timings = load_word_timings(LRC, write_words(tmp_path, document), lines)
    assert timings[0] is None
    assert [w.text for w in timings[2]] == ["Au"]


def test_no_usable_word_at_all_gives_nothing(tmp_path):
    lines = parse_lrc(LRC)
    document = words_document()
    document["lignes"][0]["mots"] = []
    assert load_word_timings(LRC, write_words(tmp_path, document), lines) is None


def test_offset_tag_shifts_words_like_lines(tmp_path):
    raw = "[offset:500]\n[00:10.00]Bonjour\n"
    lines = parse_lrc(raw)
    document = {
        "version": 1,
        "lrc": lyrics_fingerprint(raw),
        "lignes": [{"t": 10.0, "txt": "Bonjour", "mots": [{"m": "Bonjour", "d": 10.2, "f": 10.8}]}],
    }
    timings = load_word_timings(raw, write_words(tmp_path, document), lines)
    assert lines[0].time == 9.5
    assert (timings[0][0].start, timings[0][0].end) == (9.7, 10.3)
