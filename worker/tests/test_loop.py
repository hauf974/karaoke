import pytest

from app.models import ImportJob, ImportStatus, KeyValue, Track, TrackStatus
from worker.db import create_db_engine, create_session_factory, initialise_schema
from worker.loop import (
    TickResult,
    claim_next_job,
    reset_interrupted_jobs,
    tick,
)
from tests.fakes import fake_pipeline
from worker.pipeline.types import PipelineResult


def add_job(session_factory, status=ImportStatus.PENDING, **fields) -> int:
    fields.setdefault("artist", "Artiste")
    fields.setdefault("title", "Titre")
    with session_factory() as session:
        job = ImportJob(status=status, **fields)
        session.add(job)
        session.commit()
        return job.id


def load_job(session_factory, job_id) -> ImportJob:
    with session_factory() as session:
        return session.get(ImportJob, job_id)


def quick_pipeline(pipeline_input):
    return fake_pipeline(pipeline_input, delay_seconds=0)


def test_pending_to_done_creates_track(session_factory):
    job_id = add_job(session_factory)

    assert tick(session_factory, quick_pipeline) is TickResult.PROCESSED

    job = load_job(session_factory, job_id)
    assert job.status is ImportStatus.DONE
    assert job.error_message is None
    with session_factory() as session:
        track = session.get(Track, job.track_id)
        assert (track.artist, track.title) == ("Artiste", "Titre")


def test_job_is_running_while_pipeline_executes(session_factory):
    job_id = add_job(session_factory)
    seen = []

    def spying_pipeline(pipeline_input):
        seen.append(load_job(session_factory, pipeline_input.job_id).status)
        return quick_pipeline(pipeline_input)

    tick(session_factory, spying_pipeline)

    assert seen == [ImportStatus.RUNNING]
    assert load_job(session_factory, job_id).status is ImportStatus.DONE


def test_pipeline_receives_the_job_reference(session_factory):
    add_job(session_factory, youtube_url="https://exemple.org/v", artist=None, title=None)
    received = []

    def recording_pipeline(pipeline_input):
        received.append(pipeline_input)
        return quick_pipeline(pipeline_input)

    tick(session_factory, recording_pipeline)

    assert received[0].youtube_url == "https://exemple.org/v"
    assert received[0].artist is None


def test_exception_sets_error_status(session_factory):
    job_id = add_job(session_factory)

    def failing_pipeline(_):
        raise RuntimeError("yt-dlp a échoué")

    assert tick(session_factory, failing_pipeline) is TickResult.PROCESSED

    job = load_job(session_factory, job_id)
    assert job.status is ImportStatus.ERROR
    assert "RuntimeError" in job.error_message
    assert "yt-dlp a échoué" in job.error_message
    assert job.track_id is None


def test_failed_job_does_not_block_the_next_one(session_factory):
    first = add_job(session_factory, title="Premier")
    second = add_job(session_factory, title="Second")
    calls = []

    def flaky_pipeline(pipeline_input):
        calls.append(pipeline_input.title)
        if pipeline_input.title == "Premier":
            raise ValueError("boum")
        return quick_pipeline(pipeline_input)

    tick(session_factory, flaky_pipeline)
    tick(session_factory, flaky_pipeline)

    assert calls == ["Premier", "Second"]
    assert load_job(session_factory, first).status is ImportStatus.ERROR
    assert load_job(session_factory, second).status is ImportStatus.DONE


def test_missing_lyrics_gives_lyrics_missing_job(session_factory):
    job_id = add_job(session_factory)

    def no_lyrics_pipeline(pipeline_input):
        result = quick_pipeline(pipeline_input)
        return PipelineResult(
            **{**result.__dict__, "lyrics_path": None, "status": TrackStatus.LYRICS_MISSING}
        )

    tick(session_factory, no_lyrics_pipeline)

    job = load_job(session_factory, job_id)
    assert job.status is ImportStatus.LYRICS_MISSING
    assert job.track_id is not None


def test_nothing_to_do_is_idle(session_factory):
    assert tick(session_factory, quick_pipeline) is TickResult.IDLE


def test_oldest_pending_job_goes_first(session_factory):
    older = add_job(session_factory, title="Ancien")
    newer = add_job(session_factory, title="Récent")

    tick(session_factory, quick_pipeline)

    assert load_job(session_factory, older).status is ImportStatus.DONE
    assert load_job(session_factory, newer).status is ImportStatus.PENDING


def test_a_job_is_claimed_only_once(session_factory):
    add_job(session_factory)
    with session_factory() as session:
        first = claim_next_job(session)
        second = claim_next_job(session)
    assert first is not None
    assert second is None


def test_running_jobs_are_not_claimed(session_factory):
    add_job(session_factory, status=ImportStatus.RUNNING)
    assert tick(session_factory, quick_pipeline) is TickResult.IDLE


def test_local_mode_leaves_jobs_untouched(session_factory):
    job_id = add_job(session_factory)
    with session_factory() as session:
        session.merge(KeyValue(key="processing_location", value="local"))
        session.commit()

    def forbidden_pipeline(_):
        pytest.fail("le pipeline ne doit pas tourner en mode local")

    assert tick(session_factory, forbidden_pipeline) is TickResult.DISABLED
    assert load_job(session_factory, job_id).status is ImportStatus.PENDING


def test_back_to_server_mode_resumes_work(session_factory):
    job_id = add_job(session_factory)
    with session_factory() as session:
        session.merge(KeyValue(key="processing_location", value="local"))
        session.commit()
    tick(session_factory, quick_pipeline)
    with session_factory() as session:
        session.get(KeyValue, "processing_location").value = "server"
        session.commit()

    assert tick(session_factory, quick_pipeline) is TickResult.PROCESSED
    assert load_job(session_factory, job_id).status is ImportStatus.DONE


def test_interrupted_jobs_are_requeued_at_startup(session_factory):
    interrupted = add_job(session_factory, status=ImportStatus.RUNNING)
    done = add_job(session_factory, status=ImportStatus.DONE)

    assert reset_interrupted_jobs(session_factory) == 1

    assert load_job(session_factory, interrupted).status is ImportStatus.PENDING
    assert load_job(session_factory, done).status is ImportStatus.DONE


def test_interrupted_jobs_held_by_a_local_agent_are_left_alone(session_factory):
    held = add_job(session_factory, status=ImportStatus.RUNNING, assigned_agent_id="agent-1")

    assert reset_interrupted_jobs(session_factory) == 0

    assert load_job(session_factory, held).status is ImportStatus.RUNNING


def test_server_processing_is_disabled_when_the_setting_was_never_written():
    engine = create_db_engine("sqlite:///:memory:")
    initialise_schema(engine)
    factory = create_session_factory(engine)
    job_id = add_job(factory)

    def forbidden_pipeline(_):
        pytest.fail("le pipeline ne doit pas tourner sans réglage explicite")

    assert tick(factory, forbidden_pipeline) is TickResult.DISABLED
    assert load_job(factory, job_id).status is ImportStatus.PENDING
    engine.dispose()
