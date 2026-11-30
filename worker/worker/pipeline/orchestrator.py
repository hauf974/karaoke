import logging
import time
from contextlib import contextmanager
from pathlib import Path

from .download import download_audio
from .normalize import normalize
from .types import PipelineInput, PipelineResult

log = logging.getLogger("worker.pipeline")


class PipelineIncomplete(Exception):
    pass


@contextmanager
def timed(job_id: int, step: str):
    started = time.monotonic()
    try:
        yield
    finally:
        seconds = time.monotonic() - started
        log.info("event=step_finished job_id=%s step=%s seconds=%.1f", job_id, step, seconds)


def work_directory(work_root: Path, job_id: int) -> Path:
    return work_root / f"import-{job_id}"


def run(pipeline_input: PipelineInput, work_root: Path = Path("/tmp")) -> PipelineResult:
    workdir = work_directory(work_root, pipeline_input.job_id)
    job_id = pipeline_input.job_id

    with timed(job_id, "download"):
        downloaded = download_audio(pipeline_input, workdir)
    log.info(
        "event=download_info job_id=%s uploader=%r title=%r duration=%s",
        job_id, downloaded.uploader, downloaded.title, downloaded.duration_seconds,
    )

    with timed(job_id, "normalize"):
        normalized = normalize(downloaded.wav_path, workdir / "normalized.wav")

    # Les étapes suivantes (séparation, paroles) sont câblées aux blocs E à G.
    raise PipelineIncomplete(f"Pipeline incomplet, wav normalisé laissé dans {normalized}")
