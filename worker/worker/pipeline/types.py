from dataclasses import dataclass

from app.models import TrackSource, TrackStatus


@dataclass(frozen=True)
class PipelineInput:
    job_id: int
    youtube_url: str | None
    artist: str | None
    title: str | None
    # Contournement du contrôle de fiabilité (section 5, jalon 6), posé par
    # l'administrateur en relançant une demande « à vérifier ».
    bypass_reliability_check: bool = False


@dataclass(frozen=True)
class PipelineResult:
    artist: str
    title: str
    duration_seconds: float
    vocal_path: str
    instrumental_path: str
    lyrics_path: str | None
    status: TrackStatus
    source: TrackSource = TrackSource.SERVER_PIPELINE
