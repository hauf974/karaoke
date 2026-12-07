import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import make_demo_track as demo  # noqa: E402
import seed_e2e_words  # noqa: E402


def _lrc() -> str:
    return demo.build_lyrics(seed_e2e_words.WORDS_ARTIST, seed_e2e_words.WORDS_TITLE, seed_e2e_words.WORDS_LYRICS)


def test_empreinte_ignore_bom_et_fins_de_ligne_windows():
    attendu = hashlib.sha1(b"A\nB").hexdigest()[:16]
    assert seed_e2e_words.lyrics_fingerprint("﻿A\r\nB\r\n") == attendu


def test_document_sans_ligne_vide_et_avec_empreinte_du_lrc():
    document = seed_e2e_words.build_words_document(_lrc())
    assert document["version"] == 1
    assert document["lrc"] == seed_e2e_words.lyrics_fingerprint(_lrc())
    textes = [ligne["txt"] for ligne in document["lignes"]]
    assert textes == [text for _, text in seed_e2e_words.WORDS_LYRICS if text]


def test_mots_croissants_et_dans_la_ligne():
    document = seed_e2e_words.build_words_document(_lrc())
    minutees = [ligne for ligne in document["lignes"] if ligne["mots"]]
    assert len(minutees) == len(seed_e2e_words.TIMED_LINES)
    for ligne in minutees:
        assert [mot["m"] for mot in ligne["mots"]] == ligne["txt"].split()
        debuts = [mot["d"] for mot in ligne["mots"]]
        assert debuts == sorted(debuts)
        assert all(mot["f"] > mot["d"] for mot in ligne["mots"])
        assert ligne["mots"][0]["d"] >= ligne["t"]


def test_une_ligne_reste_sans_minutage_pour_le_remplissage():
    document = seed_e2e_words.build_words_document(_lrc())
    assert any(not ligne["mots"] for ligne in document["lignes"])


def test_decompte_possible_avant_la_reprise():
    # Ligne de silence à 14 s (chant estimé 1,2 s) puis reprise à 28 s : trou de plus de 4 s.
    temps = dict((text, time) for time, text in seed_e2e_words.WORDS_LYRICS)
    assert temps["Reprise après un long passage instrumental"] - (14.0 + 1.2) >= 4


def test_depot_a_cote_du_lrc(tmp_path):
    dossier = tmp_path / "piste-1"
    dossier.mkdir()
    (dossier / "lyrics.lrc").write_text(_lrc(), encoding="utf-8")
    autre = tmp_path / "piste-2"
    autre.mkdir()
    (autre / "lyrics.lrc").write_text("[ti:Autre]\n[00:01.00]Salut\n", encoding="utf-8")
    trouve = seed_e2e_words.find_lyrics_file(tmp_path, seed_e2e_words.WORDS_TITLE)
    assert trouve == dossier / "lyrics.lrc"
    destination = seed_e2e_words.write_words_file(trouve)
    assert destination == dossier / "words.json"
    assert json.loads(destination.read_text(encoding="utf-8"))["lrc"] == seed_e2e_words.lyrics_fingerprint(_lrc())


def test_piste_introuvable(tmp_path):
    assert seed_e2e_words.find_lyrics_file(tmp_path, "Absent") is None
