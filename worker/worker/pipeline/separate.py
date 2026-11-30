import logging
import subprocess
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from demucs.apply import apply_model
from demucs.audio import AudioFile
from demucs.pretrained import get_model

log = logging.getLogger("worker.pipeline")

MODEL_NAME = "mdx_extra_q"
OPUS_BITRATE = "96k"


class SeparationError(Exception):
    pass


@dataclass(frozen=True)
class SeparationResult:
    vocal_path: Path
    instrumental_path: Path
    seconds: float


@lru_cache(maxsize=1)
def load_model():
    started = time.monotonic()
    model = get_model(MODEL_NAME)
    model.eval()
    log.info("event=model_loaded model=%s seconds=%.1f", MODEL_NAME, time.monotonic() - started)
    return model


def encode_opus(samples: np.ndarray, sample_rate: int, destination: Path) -> None:
    """`samples` : tableau (temps, canaux) en flottants entre -1 et 1."""
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "f32le", "-ar", str(sample_rate), "-ac", str(samples.shape[1]), "-i", "pipe:",
        "-c:a", "libopus", "-b:a", OPUS_BITRATE, "-vbr", "on",
        str(destination),
    ]
    completed = subprocess.run(
        command,
        input=np.ascontiguousarray(samples, dtype="<f4").tobytes(),
        capture_output=True,
    )
    if completed.returncode != 0:
        raise SeparationError(f"Encodage opus échoué : {completed.stderr.decode(errors='replace').strip()}")


def separate(source: Path, out_dir: Path, torch_threads: int = 1) -> SeparationResult:
    started = time.monotonic()
    torch.set_num_threads(torch_threads)
    model = load_model()

    wav = AudioFile(source).read(
        streams=0, samplerate=model.samplerate, channels=model.audio_channels
    )
    reference = wav.mean(0)
    wav = (wav - reference.mean()) / reference.std()

    with torch.no_grad():
        sources = apply_model(
            model, wav[None], device="cpu", shifts=1, split=True, overlap=0.25, progress=False
        )[0]
    sources = sources * reference.std() + reference.mean()

    vocals_index = model.sources.index("vocals")
    vocals = sources[vocals_index]
    instrumental = sum(stem for index, stem in enumerate(sources) if index != vocals_index)

    out_dir.mkdir(parents=True, exist_ok=True)
    vocal_path = out_dir / "vocal.opus"
    instrumental_path = out_dir / "instrumental.opus"
    for stem, path in ((vocals, vocal_path), (instrumental, instrumental_path)):
        samples = stem.clamp(-1, 1).t().numpy()
        encode_opus(samples, model.samplerate, path)

    return SeparationResult(vocal_path, instrumental_path, time.monotonic() - started)
