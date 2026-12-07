from app.models import ImportStatus
from tests.test_loop import add_job, load_job, quick_pipeline
from worker.loop import finish_with_error, process_job, tick
from worker.pipeline.reliability import ReliabilityCheckFailed


def test_unreliable_version_sends_the_job_to_check(session_factory):
    job_id = add_job(session_factory)

    def unreliable(_):
        raise ReliabilityCheckFailed("Aucune version conforme trouvée")

    tick(session_factory, unreliable)

    job = load_job(session_factory, job_id)
    assert job.status is ImportStatus.TO_CHECK
    assert job.error_message == "Aucune version conforme trouvée"
    assert job.track_id is None


def test_admin_bypass_reaches_the_pipeline(session_factory):
    job_id = add_job(session_factory, bypass_reliability_check=True)
    received = []

    def recording(pipeline_input):
        received.append(pipeline_input)
        return quick_pipeline(pipeline_input)

    process_job(session_factory, job_id, recording)
    assert received[0].bypass_reliability_check is True


def test_finish_with_error_defaults_to_error(session_factory):
    job_id = add_job(session_factory, status=ImportStatus.RUNNING)
    finish_with_error(session_factory, job_id, "x" * 3000)
    job = load_job(session_factory, job_id)
    assert job.status is ImportStatus.ERROR and len(job.error_message) == 2000
