import time

from app.models import TrackStatus

from worker.pipeline.types import PipelineInput, PipelineResult


def fake_pipeline(pipeline_input: PipelineInput, delay_seconds: float = 2.0) -> PipelineResult:
    time.sleep(delay_seconds)
    return PipelineResult(
        artist=pipeline_input.artist or "Artiste factice",
        title=pipeline_input.title or "Titre factice",
        duration_seconds=180.0,
        vocal_path="fake/vocal.opus",
        instrumental_path="fake/instrumental.opus",
        lyrics_path="fake/lyrics.lrc",
        status=TrackStatus.READY,
    )
