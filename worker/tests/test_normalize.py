import pytest

from tests.conftest import make_tone, measure_lufs
from worker.pipeline.normalize import NormalizeError, normalize


@pytest.mark.parametrize("volume", [0.03, 0.5])
def test_normalize_reaches_target_loudness(tmp_path, volume):
    source = tmp_path / "source.wav"
    destination = tmp_path / "normalized.wav"
    make_tone(source, volume=volume)
    assert abs(measure_lufs(source) + 12) > 2

    result = normalize(source, destination)

    assert result == destination
    assert abs(measure_lufs(destination) - (-12.0)) <= 0.5


def test_normalize_keeps_cd_format(tmp_path):
    source = tmp_path / "source.wav"
    make_tone(source)
    normalize(source, tmp_path / "out.wav")

    import subprocess

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,codec_name",
         "-of", "csv=p=0", str(tmp_path / "out.wav")],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert probe == "pcm_s16le,44100"


def test_normalize_rejects_silence(tmp_path):
    source = tmp_path / "silence.wav"
    make_tone(source, volume=0)
    with pytest.raises(NormalizeError):
        normalize(source, tmp_path / "out.wav")


def test_normalize_fails_on_unreadable_input(tmp_path):
    broken = tmp_path / "broken.wav"
    broken.write_bytes(b"pas de l'audio")
    with pytest.raises(NormalizeError):
        normalize(broken, tmp_path / "out.wav")
