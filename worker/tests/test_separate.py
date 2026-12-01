import subprocess

import numpy as np
import pytest

from worker.pipeline.separate import encode_opus, separate


def duration_of(path) -> float:
    return float(
        subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, check=True,
        ).stdout
    )


def codec_of(path) -> str:
    return subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def test_encode_opus_writes_a_readable_file(tmp_path):
    samples = (np.random.default_rng(0).uniform(-0.3, 0.3, (44100 * 2, 2))).astype("float32")
    destination = tmp_path / "out.opus"

    encode_opus(samples, 44100, destination)

    assert codec_of(destination) == "opus"
    assert duration_of(destination) == pytest.approx(2.0, abs=0.2)


@pytest.mark.slow
def test_separate_short_noise_gives_two_opus_files(tmp_path):
    source = tmp_path / "noise.wav"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "anoisesrc=color=white:amplitude=0.2:duration=6:sample_rate=44100",
         "-ac", "2", str(source)],
        check=True,
    )

    result = separate(source, tmp_path / "stems")

    for path in (result.vocal_path, result.instrumental_path):
        assert path.exists()
        assert codec_of(path) == "opus"
        assert duration_of(path) == pytest.approx(6.0, abs=0.5)
    assert result.seconds > 0
