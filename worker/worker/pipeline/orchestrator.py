import logging
import shutil
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

from app.models import TrackStatus

from .download import DownloadResult, download_audio
from .library import slugify
from .lyrics import fetch_lyrics
from .normalize import normalize
from .reliability import check_reliability
from .separate import separate
from .types import PipelineInput, PipelineResult

log = logging.getLogger("worker.pipeline")


@contextmanager
def timed(job_id: int, step: str, on_step: Callable[[str], None] | None = None):
    if on_step is not None:
        on_step(step)
    started = time.monotonic()
    try:
        yield
    finally:
        seconds = time.monotonic() - started
        log.info("event=step_finished job_id=%s step=%s seconds=%.1f", job_id, step, seconds)


def work_directory(work_root: Path, job_id: int) -> Path:
    return work_root / f"import-{job_id}"


def resolve_metadata(pipeline_input: PipelineInput, downloaded: DownloadResult) -> tuple[str, str]:
    if pipeline_input.artist and pipeline_input.title:
        return pipeline_input.artist, pipeline_input.title
    if downloaded.artist and downloaded.track:
        return downloaded.artist, downloaded.track
    video_title = downloaded.title or "Titre inconnu"
    if " - " in video_title:
        artist, title = video_title.split(" - ", 1)
        return artist.strip(), title.strip()
    return downloaded.uploader or "Artiste inconnu", video_title


def free_directory(library_dir: Path, artist: str, title: str, job_id: int) -> Path:
    directory = library_dir / slugify(artist) / slugify(title)
    if directory.exists():
        directory = directory.with_name(f"{directory.name}-{job_id}")
    return directory


def run(
    pipeline_input: PipelineInput,
    work_root: Path = Path("/tmp"),
    library_dir: Path = Path("/library"),
    torch_threads: int = 1,
    on_step: Callable[[str], None] | None = None,
) -> PipelineResult:
    job_id = pipeline_input.job_id
    workdir = work_directory(work_root, job_id)
    try:
        with timed(job_id, "download", on_step):
            downloaded = download_audio(pipeline_input, workdir)
        log.info(
            "event=download_info job_id=%s uploader=%r title=%r duration=%s",
            job_id, downloaded.uploader, downloaded.title, downloaded.duration_seconds,
        )

        artist, title = resolve_metadata(pipeline_input, downloaded)

        # Section 5 : ne s'applique qu'aux demandes résolues par recherche, pas à
        # un import par URL explicite (vidéo déjà choisie), ni quand
        # l'administrateur a forcé le passage après avoir vérifié lui-même.
        if pipeline_input.youtube_url is None and not pipeline_input.bypass_reliability_check:
            check_reliability(
                video_title=downloaded.title or "",
                duration_seconds=float(downloaded.duration_seconds or 0),
                requested_artist=artist,
                requested_title=title,
            )

        with timed(job_id, "normalize", on_step):
            normalized = normalize(downloaded.wav_path, workdir / "normalized.wav")

        with timed(job_id, "separate", on_step):
            stems = separate(normalized, workdir / "stems", torch_threads=torch_threads)

        destination = free_directory(library_dir, artist, title, job_id)
        destination.mkdir(parents=True)
        shutil.move(stems.vocal_path, destination / "vocal.opus")
        shutil.move(stems.instrumental_path, destination / "instrumental.opus")
        relative = destination.relative_to(library_dir)

        with timed(job_id, "lyrics", on_step):
            lyrics = fetch_lyrics(artist, title, downloaded.duration_seconds, destination)

        return PipelineResult(
            artist=artist,
            title=title,
            duration_seconds=float(downloaded.duration_seconds or 0),
            vocal_path=str(relative / "vocal.opus"),
            instrumental_path=str(relative / "instrumental.opus"),
            lyrics_path=str(relative / lyrics.path.name) if lyrics.path else None,
            status=TrackStatus.READY if lyrics.synced else TrackStatus.LYRICS_MISSING,
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
