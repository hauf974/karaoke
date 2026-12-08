"""Minutage au mot facultatif (`words.json`) dans les bundles envoyés depuis le PC (sprint 5)."""

import json

import pytest

from app.bundle import BundleError, check_words
from tests.test_upload import admin, make_bundle, opus_bytes, replace, upload  # noqa: F401

WORDS = {"version": 1, "lrc": "0123456789abcdef", "audio": "voix", "modele": "small", "langue": "fr",
         "resume": {"niveau": "ok"}, "lignes": [{"t": 1.0, "txt": "Ligne", "mots": [], "ecart": 0.0}]}


def words_bytes(**changes) -> bytes:
    return json.dumps({**WORDS, **changes}).encode()


def words_on_disk(settings, body):
    return settings.library_dir / body["vocal_path"].replace("vocal.opus", "words.json")


def test_words_are_stored_next_to_the_lyrics(admin, settings, opus_bytes):
    response = upload(admin, make_bundle(opus_bytes, extra={"words.json": words_bytes()}))
    assert response.status_code == 201
    body = response.json()
    assert json.loads(words_on_disk(settings, body).read_text(encoding="utf-8")) == WORDS
    assert body["lyrics_path"].endswith("lyrics.lrc")


def test_bundle_without_words_is_unchanged(admin, settings, opus_bytes):
    body = upload(admin, make_bundle(opus_bytes)).json()
    assert not words_on_disk(settings, body).exists()


def test_words_without_lyrics_are_refused(admin, settings, opus_bytes):
    response = upload(admin, make_bundle(opus_bytes, lyrics=False, extra={"words.json": words_bytes()}))
    assert response.status_code == 422
    assert "lyrics.lrc" in response.json()["detail"]


@pytest.mark.parametrize("content", [b"pas du json", b"[]", json.dumps({"lrc": 3, "lignes": []}).encode()])
def test_malformed_words_are_refused(admin, opus_bytes, content):
    response = upload(admin, make_bundle(opus_bytes, extra={"words.json": content}))
    assert response.status_code == 422


def test_replace_brings_new_words(admin, settings, opus_bytes):
    created = upload(admin, make_bundle(opus_bytes, extra={"words.json": words_bytes()})).json()
    response = replace(admin, created["id"], make_bundle(opus_bytes, extra={"words.json": words_bytes(lrc="nouvelle")}))
    assert response.status_code == 200
    assert json.loads(words_on_disk(settings, created).read_text(encoding="utf-8"))["lrc"] == "nouvelle"


def test_replace_with_new_lyrics_drops_stale_words(admin, settings, opus_bytes):
    created = upload(admin, make_bundle(opus_bytes, extra={"words.json": words_bytes()})).json()
    assert replace(admin, created["id"], make_bundle(opus_bytes)).status_code == 200
    assert not words_on_disk(settings, created).exists()


def test_replace_without_lyrics_keeps_the_words(admin, settings, opus_bytes):
    created = upload(admin, make_bundle(opus_bytes, extra={"words.json": words_bytes()})).json()
    assert replace(admin, created["id"], make_bundle(opus_bytes, lyrics=False)).status_code == 200
    assert words_on_disk(settings, created).exists()


class TestCheckWords:
    def test_absent(self, tmp_path):
        assert check_words(tmp_path) is False

    def test_present_with_lyrics(self, tmp_path):
        (tmp_path / "lyrics.lrc").write_text("[00:01.00] Ligne", encoding="utf-8")
        (tmp_path / "words.json").write_bytes(words_bytes())
        assert check_words(tmp_path) is True

    def test_present_without_lyrics(self, tmp_path):
        (tmp_path / "words.json").write_bytes(words_bytes())
        with pytest.raises(BundleError):
            check_words(tmp_path)
