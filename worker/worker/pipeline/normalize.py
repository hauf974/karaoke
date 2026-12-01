import json
import re
import subprocess
from pathlib import Path

TARGET_LUFS = -12.0
TRUE_PEAK_DB = -1.0
LOUDNESS_RANGE = 11.0


class NormalizeError(Exception):
    pass


def _loudnorm(extra: str = "") -> str:
    return f"loudnorm=I={TARGET_LUFS}:TP={TRUE_PEAK_DB}:LRA={LOUDNESS_RANGE}{extra}"


def _run_ffmpeg(arguments: list[str]) -> str:
    command = ["ffmpeg", "-hide_banner", "-nostats", "-y", *arguments]
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        raise NormalizeError(f"ffmpeg a échoué : {completed.stderr.strip()[-500:]}")
    return completed.stderr


def measure(source: Path) -> dict[str, str]:
    report = _run_ffmpeg(
        ["-i", str(source), "-af", _loudnorm(":print_format=json"), "-f", "null", "-"]
    )
    blocks = re.findall(r"\{[^{}]*\}", report, flags=re.DOTALL)
    if not blocks:
        raise NormalizeError("Mesure loudnorm introuvable dans la sortie de ffmpeg")
    return json.loads(blocks[-1])


def normalize(source: Path, destination: Path) -> Path:
    stats = measure(source)
    if stats["input_i"] in ("-inf", "inf"):
        raise NormalizeError("Piste silencieuse, normalisation impossible")
    second_pass = _loudnorm(
        f":measured_I={stats['input_i']}"
        f":measured_TP={stats['input_tp']}"
        f":measured_LRA={stats['input_lra']}"
        f":measured_thresh={stats['input_thresh']}"
        f":offset={stats['target_offset']}"
        ":linear=true"
    )
    _run_ffmpeg(
        [
            "-i", str(source),
            "-af", second_pass,
            "-ar", "44100", "-c:a", "pcm_s16le",
            str(destination),
        ]
    )
    return destination
