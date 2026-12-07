import logging
import signal
import threading
from collections.abc import Callable
from enum import StrEnum
from functools import partial

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.models import ImportJob, ImportStatus, KeyValue, Track, TrackStatus
from app.models.base import utcnow

from .config import WorkerSettings
from .db import create_db_engine, create_session_factory, initialise_schema
from .pipeline import orchestrator
from .pipeline.reliability import ReliabilityCheckFailed
from .pipeline.types import PipelineInput, PipelineResult

log = logging.getLogger("worker.loop")

Pipeline = Callable[[PipelineInput], PipelineResult]
SessionFactory = sessionmaker[Session]


class TickResult(StrEnum):
    PROCESSED = "processed"
    IDLE = "idle"
    DISABLED = "disabled"


def event(name: str, **fields: object) -> str:
    parts = [f"event={name}"] + [f"{key}={value}" for key, value in fields.items()]
    return " ".join(parts)


def read_processing_location(session: Session) -> str:
    row = session.get(KeyValue, "processing_location")
    return row.value if row is not None else "local"


def claim_next_job(session: Session) -> int | None:
    # Un seul UPDATE ... RETURNING : sélection et passage en running sont atomiques.
    oldest_pending = (
        select(ImportJob.id)
        .where(ImportJob.status == ImportStatus.PENDING)
        .order_by(ImportJob.created_at, ImportJob.id)
        .limit(1)
        .scalar_subquery()
    )
    statement = (
        update(ImportJob)
        .where(ImportJob.id == oldest_pending)
        .where(ImportJob.status == ImportStatus.PENDING)
        .values(status=ImportStatus.RUNNING, updated_at=utcnow())
        .returning(ImportJob.id)
    )
    job_id = session.execute(statement).scalar_one_or_none()
    session.commit()
    return job_id


def reset_interrupted_jobs(session_factory: SessionFactory) -> int:
    with session_factory() as session:
        statement = (
            update(ImportJob)
            .where(ImportJob.status == ImportStatus.RUNNING)
            .where(ImportJob.assigned_agent_id.is_(None))
            .values(status=ImportStatus.PENDING, updated_at=utcnow())
        )
        count = session.execute(statement).rowcount
        session.commit()
    return count


def finish_with_error(
    session_factory: SessionFactory,
    job_id: int,
    message: str,
    status: ImportStatus = ImportStatus.ERROR,
) -> None:
    with session_factory() as session:
        job = session.get(ImportJob, job_id)
        job.status = status
        job.error_message = message[:2000]
        session.commit()


def finish_with_result(
    session_factory: SessionFactory, job_id: int, result: PipelineResult
) -> None:
    with session_factory() as session:
        track = Track(
            artist=result.artist,
            title=result.title,
            duration_seconds=result.duration_seconds,
            vocal_path=result.vocal_path,
            instrumental_path=result.instrumental_path,
            lyrics_path=result.lyrics_path,
            status=result.status,
            source=result.source,
        )
        session.add(track)
        session.flush()
        job = session.get(ImportJob, job_id)
        job.track_id = track.id
        job.error_message = None
        job.status = (
            ImportStatus.LYRICS_MISSING
            if result.status == TrackStatus.LYRICS_MISSING
            else ImportStatus.DONE
        )
        session.commit()


def process_job(session_factory: SessionFactory, job_id: int, pipeline: Pipeline) -> None:
    with session_factory() as session:
        job = session.get(ImportJob, job_id)
        pipeline_input = PipelineInput(
            job_id=job.id,
            youtube_url=job.youtube_url,
            artist=job.artist,
            title=job.title,
            bypass_reliability_check=bool(job.bypass_reliability_check),
        )

    log.info(event("job_started", job_id=job_id))
    try:
        result = pipeline(pipeline_input)
    except ReliabilityCheckFailed as exc:
        # Section 5 : pas une erreur, la demande attend la décision de l'administrateur.
        log.warning(event("job_to_check", job_id=job_id))
        finish_with_error(session_factory, job_id, str(exc), status=ImportStatus.TO_CHECK)
        return
    except Exception as exc:
        log.exception(event("job_failed", job_id=job_id))
        finish_with_error(session_factory, job_id, f"{type(exc).__name__}: {exc}")
        return
    finish_with_result(session_factory, job_id, result)
    log.info(event("job_finished", job_id=job_id, track_status=result.status.value))


def tick(session_factory: SessionFactory, pipeline: Pipeline) -> TickResult:
    with session_factory() as session:
        if read_processing_location(session) == "local":
            return TickResult.DISABLED
        job_id = claim_next_job(session)
    if job_id is None:
        return TickResult.IDLE
    process_job(session_factory, job_id, pipeline)
    return TickResult.PROCESSED


def run(settings: WorkerSettings | None = None, pipeline: Pipeline | None = None) -> None:
    settings = settings or WorkerSettings()
    pipeline = pipeline or partial(
        orchestrator.run,
        work_root=settings.work_dir,
        library_dir=settings.library_dir,
        torch_threads=settings.torch_threads,
    )
    engine = create_db_engine(settings.database_path)
    initialise_schema(engine)
    session_factory = create_session_factory(engine)

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    interrupted = reset_interrupted_jobs(session_factory)
    log.info(event("worker_started", requeued_jobs=interrupted))

    waits = {
        TickResult.PROCESSED: 0.0,
        TickResult.IDLE: settings.poll_seconds,
        TickResult.DISABLED: settings.local_mode_sleep_seconds,
    }
    while not stop.is_set():
        try:
            outcome = tick(session_factory, pipeline)
        except Exception:
            log.exception(event("tick_failed"))
            stop.wait(settings.poll_seconds)
            continue
        if outcome is TickResult.DISABLED:
            log.info(event("processing_location_local", action="sleep"))
        stop.wait(waits[outcome])

    engine.dispose()
    log.info(event("worker_stopped"))
