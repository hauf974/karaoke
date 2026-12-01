import subprocess

import numpy as np
import pytest

from worker.pipeline.separate import SeparationError, encode_opus, select_device, separate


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


class TestSelectDevice:
    def test_defaults_to_cpu_without_cuda(self, monkeypatch):
        monkeypatch.delenv("KARAOKE_DEVICE", raising=False)
        monkeypatch.setattr("torch.cuda.is_available", lambda: False)
        assert select_device() == "cpu"

    def test_defaults_to_cuda_when_available(self, monkeypatch):
        monkeypatch.delenv("KARAOKE_DEVICE", raising=False)
        monkeypatch.setattr("torch.cuda.is_available", lambda: True)
        assert select_device() == "cuda"

    def test_auto_is_equivalent_to_no_variable(self, monkeypatch):
        monkeypatch.setenv("KARAOKE_DEVICE", "auto")
        monkeypatch.setattr("torch.cuda.is_available", lambda: True)
        assert select_device() == "cuda"

    def test_forces_cpu_even_if_cuda_available(self, monkeypatch):
        monkeypatch.setenv("KARAOKE_DEVICE", "cpu")
        monkeypatch.setattr("torch.cuda.is_available", lambda: True)
        assert select_device() == "cpu"

    def test_forces_cuda_even_if_unavailable(self, monkeypatch):
        # Forcer est une décision explicite de l'administrateur : on ne
        # revérifie pas la disponibilité, torch échouera avec un message
        # clair si la machine n'a vraiment pas de carte compatible.
        monkeypatch.setenv("KARAOKE_DEVICE", "cuda")
        monkeypatch.setattr("torch.cuda.is_available", lambda: False)
        assert select_device() == "cuda"

    def test_is_case_insensitive(self, monkeypatch):
        monkeypatch.setenv("KARAOKE_DEVICE", "CUDA")
        monkeypatch.setattr("torch.cuda.is_available", lambda: False)
        assert select_device() == "cuda"

    def test_rejects_unknown_value(self, monkeypatch):
        monkeypatch.setenv("KARAOKE_DEVICE", "tpu")
        with pytest.raises(SeparationError):
            select_device()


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
