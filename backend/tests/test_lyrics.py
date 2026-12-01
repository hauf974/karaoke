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
