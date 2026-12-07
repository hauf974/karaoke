import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from app.models import TrackStatus  # noqa: E402
import local_import  # noqa: E402
from worker.pipeline.types import PipelineResult  # noqa: E402


def make_result(library: Path, lyrics: str | None) -> PipelineResult:
    directory = library / "artiste" / "titre"
    directory.mkdir(parents=True)
    (directory / "vocal.opus").write_bytes(b"voix")
    (directory / "instrumental.opus").write_bytes(b"musique")
    lyrics_path = None
    if lyrics:
        (directory / lyrics).write_text("[00:01.00] Ligne", encoding="utf-8")
        lyrics_path = f"artiste/titre/{lyrics}"
    return PipelineResult(
        artist="Éric", title="Ça va", duration_seconds=181.5,
        vocal_path="artiste/titre/vocal.opus",
        instrumental_path="artiste/titre/instrumental.opus",
        lyrics_path=lyrics_path,
        status=TrackStatus.READY if lyrics == "lyrics.lrc" else TrackStatus.LYRICS_MISSING,
    )


def read_bundle(path: Path) -> tuple[set[str], dict]:
    with zipfile.ZipFile(path) as archive:
        return set(archive.namelist()), json.loads(archive.read("metadata.json"))


def test_bundle_with_synced_lyrics(tmp_path):
    result = make_result(tmp_path / "lib", "lyrics.lrc")
    bundle = local_import.build_bundle(result, tmp_path / "lib", tmp_path / "b.zip")

    names, metadata = read_bundle(bundle)
    assert names == {"vocal.opus", "instrumental.opus", "lyrics.lrc", "metadata.json"}
    assert metadata == {
        "artist": "Éric", "title": "Ça va", "duration_seconds": 181.5, "source": "local_bundle",
    }


@pytest.mark.parametrize("lyrics", [None, "lyrics.txt"])
def test_bundle_without_synced_lyrics_omits_them(tmp_path, lyrics):
    result = make_result(tmp_path / "lib", lyrics)
    bundle = local_import.build_bundle(result, tmp_path / "lib", tmp_path / "b.zip")
    assert read_bundle(bundle)[0] == {"vocal.opus", "instrumental.opus", "metadata.json"}



def test_bundle_carries_word_timings_next_to_the_lyrics(tmp_path):
    result = make_result(tmp_path / "lib", "lyrics.lrc")
    (tmp_path / "lib" / "artiste" / "titre" / "words.json").write_text('{"version": 1}', encoding="utf-8")
    bundle = local_import.build_bundle(result, tmp_path / "lib", tmp_path / "b.zip")

    assert read_bundle(bundle)[0] == {
        "vocal.opus", "instrumental.opus", "lyrics.lrc", "words.json", "metadata.json",
    }
    with zipfile.ZipFile(bundle) as archive:
        assert archive.read("words.json") == b'{"version": 1}'


def test_word_timings_without_synced_lyrics_are_not_sent(tmp_path):
    result = make_result(tmp_path / "lib", "lyrics.txt")
    (tmp_path / "lib" / "artiste" / "titre" / "words.json").write_text("{}", encoding="utf-8")
    bundle = local_import.build_bundle(result, tmp_path / "lib", tmp_path / "b.zip")
    assert "words.json" not in read_bundle(bundle)[0]

def test_script_requires_a_reference_and_a_password():
    script = Path(local_import.__file__)
    no_reference = subprocess.run(
        [sys.executable, str(script), "--server", "http://x"], capture_output=True, text=True
    )
    assert no_reference.returncode == 2 and "--artist" in no_reference.stderr

    no_password = subprocess.run(
        [sys.executable, str(script), "--server", "http://x", "--artist", "A", "--title", "T"],
        capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"},
    )
    assert no_password.returncode == 2 and "ADMIN_PASSWORD" in no_password.stderr
