import subprocess
from dataclasses import dataclass
from pathlib import Path

from yt_dlp import YoutubeDL

from .types import PipelineInput


class DownloadError(Exception):
    pass


@dataclass(frozen=True)
class DownloadResult:
    wav_path: Path
    uploader: str | None
    title: str | None
    duration_seconds: float | None
    artist: str | None = None
    track: str | None = None


def build_query(pipeline_input: PipelineInput) -> str:
    """Adresse à télécharger.

    Une demande par artiste et titre passe d'abord par le choix de la version
    (`version_choice.choose_version`, appelé par l'orchestrateur), qui fournit
    l'URL : plus de `ytsearch1:`, qui prenait le premier résultat venu.
    """
    if pipeline_input.youtube_url:
        return pipeline_input.youtube_url
    raise DownloadError("Aucune URL à télécharger : la version doit être choisie avant le téléchargement")


def download_audio(pipeline_input: PipelineInput, workdir: Path) -> DownloadResult:
    workdir.mkdir(parents=True, exist_ok=True)
    options = {
        "format": "bestaudio/best",
        "outtmpl": str(workdir / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "noprogress": True,
        "no_warnings": True,
    }
    with YoutubeDL(options) as downloader:
        info = downloader.extract_info(build_query(pipeline_input), download=True)

    if info and info.get("entries"):
        info = next((entry for entry in info["entries"] if entry), None)
    if not info:
        raise DownloadError("Aucune vidéo trouvée pour cette demande")
    downloads = info.get("requested_downloads") or []
    if not downloads or not downloads[0].get("filepath"):
        raise DownloadError("yt-dlp n'a produit aucun fichier audio")

    wav_path = workdir / "download.wav"
    convert_to_wav(Path(downloads[0]["filepath"]), wav_path)
    return DownloadResult(
        wav_path=wav_path,
        uploader=info.get("uploader"),
        title=info.get("title"),
        duration_seconds=info.get("duration"),
        artist=info.get("artist"),
        track=info.get("track"),
    )


def convert_to_wav(source: Path, destination: Path) -> None:
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source),
        "-vn", "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le",
        str(destination),
    ]
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        raise DownloadError(f"Conversion ffmpeg en wav échouée : {completed.stderr.strip()}")
