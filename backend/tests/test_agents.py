import asyncio
from contextlib import suppress
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.maintenance import requeue_expired_jobs, run_maintenance
from app.models import ImportJob, ImportStatus, LocalAgent
from app.routes import admin_agents
from tests.conftest import ADMIN_PASSWORD, REMOTE_PASSWORD

AGENT = "3f2b9c1e-0000-4000-8000-000000000001"
OTHER = "3f2b9c1e-0000-4000-8000-000000000002"
BASE = "/api/admin/local-agents"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 1, 20, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock(monkeypatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(admin_agents, "utcnow", fake)
    return fake


@pytest.fixture
def admin(client):
    assert client.post("/api/admin/login", json={"password": ADMIN_PASSWORD}).status_code == 200
    return client


def register(client, agent_id=AGENT, name="portable-ab12"):
    return client.post(f"{BASE}/register", json={"id": agent_id, "name": name})


def add_job(client, **values) -> int:
    with client.app.state.session_factory() as session:
        job = ImportJob(artist="A", title="T", **values)
        session.add(job)
        session.commit()
        return job.id


def read_job(client, job_id: int) -> ImportJob:
    with client.app.state.session_factory() as session:
        return session.get(ImportJob, job_id)


@pytest.mark.parametrize(
    "method, path",
    [
        ("post", f"{BASE}/register"),
        ("put", f"{BASE}/{AGENT}/heartbeat"),
        ("post", f"{BASE}/{AGENT}/unregister"),
        ("get", BASE),
    ],
)
def test_routes_reject_anonymous_and_remote(client, method, path):
    assert getattr(client, method)(path).status_code == 401
    client.post("/api/remote/login", json={"password": REMOTE_PASSWORD})
    assert getattr(client, method)(path).status_code == 401


def test_register_creates_the_agent(admin, clock):
    response = register(admin)

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["name"], body["online"]) == (AGENT, "portable-ab12", True)
    with admin.app.state.session_factory() as session:
        agent = session.get(LocalAgent, AGENT)
        assert agent.first_seen == agent.last_seen == clock.now


def test_register_again_updates_name_and_last_seen_only(admin, clock):
    register(admin)
    first_seen = clock.now
    clock.advance(60)

    response = register(admin, name="nouveau-nom")

    assert response.status_code == 200
    with admin.app.state.session_factory() as session:
        agent = session.get(LocalAgent, AGENT)
        assert agent.name == "nouveau-nom"
        assert agent.first_seen == first_seen
        assert agent.last_seen == clock.now
        assert len(list(session.scalars(select(LocalAgent)))) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"id": AGENT},
        {"name": "x"},
        {"id": "", "name": "x"},
        {"id": AGENT, "name": "  "},
        {"id": "../etc", "name": "x"},
        {"id": "a" * 65, "name": "x"},
    ],
)
def test_register_rejects_invalid_payloads(admin, payload):
    assert admin.post(f"{BASE}/register", json=payload).status_code == 422


def test_heartbeat_updates_last_seen(admin, clock):
    register(admin)
    clock.advance(10)

    response = admin.put(f"{BASE}/{AGENT}/heartbeat")

    assert response.status_code == 200
    with admin.app.state.session_factory() as session:
        assert session.get(LocalAgent, AGENT).last_seen == clock.now


def test_heartbeat_of_unknown_agent_is_404(admin):
    assert admin.put(f"{BASE}/{AGENT}/heartbeat").status_code == 404


def test_heartbeat_keeps_the_lock_of_running_jobs(admin, clock):
    register(admin)
    mine = add_job(
        admin, status=ImportStatus.RUNNING, assigned_agent_id=AGENT, locked_until=clock.now
    )
    theirs = add_job(
        admin, status=ImportStatus.RUNNING, assigned_agent_id=OTHER, locked_until=clock.now
    )
    clock.advance(10)

    admin.put(f"{BASE}/{AGENT}/heartbeat")

    expected = clock.now + timedelta(seconds=admin_agents.JOB_LOCK_SECONDS)
    assert read_job(admin, mine).locked_until == expected
    assert read_job(admin, theirs).locked_until == clock.now - timedelta(seconds=10)


def test_unregister_removes_the_agent(admin, clock):
    register(admin)

    assert admin.post(f"{BASE}/{AGENT}/unregister").status_code == 204

    assert admin.get(BASE).json() == []
    assert admin.put(f"{BASE}/{AGENT}/heartbeat").status_code == 404


def test_unregister_unknown_agent_is_harmless(admin):
    assert admin.post(f"{BASE}/{AGENT}/unregister").status_code == 204


def test_unregister_releases_only_its_running_jobs(admin, clock):
    register(admin)
    register(admin, agent_id=OTHER, name="autre")
    held = add_job(
        admin,
        status=ImportStatus.RUNNING,
        assigned_agent_id=AGENT,
        locked_until=clock.now + timedelta(minutes=10),
        attempts=1,
    )
    finished = add_job(admin, status=ImportStatus.DONE, assigned_agent_id=AGENT)
    other = add_job(
        admin, status=ImportStatus.RUNNING, assigned_agent_id=OTHER, locked_until=clock.now
    )

    admin.post(f"{BASE}/{AGENT}/unregister")

    job = read_job(admin, held)
    assert (job.status, job.assigned_agent_id, job.locked_until) == (
        ImportStatus.PENDING,
        None,
        None,
    )
    assert job.attempts == 1
    assert read_job(admin, finished).status is ImportStatus.DONE
    assert read_job(admin, other).assigned_agent_id == OTHER
    assert read_job(admin, other).status is ImportStatus.RUNNING


def test_list_is_sorted_by_last_seen_and_flags_offline_agents(admin, clock):
    register(admin, agent_id=OTHER, name="ancien")
    clock.advance(admin_agents.AGENT_OFFLINE_SECONDS - 1)
    register(admin, name="récent")

    agents = admin.get(BASE).json()
    assert [(a["name"], a["online"]) for a in agents] == [("récent", True), ("ancien", True)]

    clock.advance(2)
    agents = admin.get(BASE).json()
    assert [(a["name"], a["online"]) for a in agents] == [("récent", True), ("ancien", False)]

    clock.advance(admin_agents.AGENT_OFFLINE_SECONDS)
    assert [a["online"] for a in admin.get(BASE).json()] == [False, False]


def test_a_heartbeat_brings_an_agent_back_online(admin, clock):
    register(admin)
    clock.advance(admin_agents.AGENT_OFFLINE_SECONDS + 60)
    assert admin.get(BASE).json()[0]["online"] is False

    admin.put(f"{BASE}/{AGENT}/heartbeat")

    assert admin.get(BASE).json()[0]["online"] is True


# --- Prise, tenue et clôture des demandes (bloc C) ---------------------------------

def claim(client, agent_id=AGENT):
    return client.post(f"{BASE}/{agent_id}/claim-next")


def test_claim_next_takes_the_oldest_pending_job(admin, clock):
    register(admin)
    first = add_job(admin)
    second = add_job(admin)

    response = claim(admin)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == first
    assert (body["status"], body["assigned_agent_id"], body["attempts"]) == ("running", AGENT, 1)
    assert body["locked_until"] == "2026-12-01T20:10:00Z"
    assert read_job(admin, second).status is ImportStatus.PENDING


def test_two_claims_in_a_row_return_different_jobs_then_nothing(admin):
    register(admin)
    register(admin, agent_id=OTHER, name="autre")
    only = add_job(admin)

    first = claim(admin)
    second = claim(admin, OTHER)

    assert first.status_code == 200 and first.json()["id"] == only
    assert second.status_code == 204
    assert read_job(admin, only).assigned_agent_id == AGENT


def test_claim_ignores_jobs_that_are_not_pending(admin):
    register(admin)
    for state in (ImportStatus.RUNNING, ImportStatus.DONE, ImportStatus.ERROR):
        add_job(admin, status=state)
    assert claim(admin).status_code == 204


def test_claim_on_an_empty_queue_is_204_with_no_body(admin):
    register(admin)
    response = claim(admin)
    assert response.status_code == 204
    assert response.content == b""


def test_claim_by_an_unregistered_agent_is_404(admin):
    add_job(admin)
    assert claim(admin).status_code == 404
    assert read_job(admin, 1).status is ImportStatus.PENDING


def test_claim_counts_attempts_and_clears_a_previous_error(admin):
    register(admin)
    add_job(admin, attempts=1, error_message="ancienne erreur")

    body = claim(admin).json()

    assert body["attempts"] == 2
    assert body["error_message"] is None


def test_claim_refreshes_the_agent_presence(admin, clock):
    register(admin)
    clock.advance(30)
    claim(admin)
    with admin.app.state.session_factory() as session:
        assert session.get(LocalAgent, AGENT).last_seen == clock.now


def test_renew_lock_pushes_the_expiry_back(admin, clock):
    register(admin)
    job_id = add_job(admin)
    claim(admin)
    clock.advance(500)

    response = admin.put(f"{BASE}/{AGENT}/jobs/{job_id}/renew-lock")

    assert response.status_code == 200
    expected = clock.now + timedelta(seconds=admin_agents.JOB_LOCK_SECONDS)
    assert read_job(admin, job_id).locked_until == expected
    with admin.app.state.session_factory() as session:
        assert session.get(LocalAgent, AGENT).last_seen == clock.now


def test_renew_lock_is_refused_to_an_agent_that_does_not_hold_the_job(admin):
    register(admin)
    register(admin, agent_id=OTHER, name="autre")
    job_id = add_job(admin)
    claim(admin)

    assert admin.put(f"{BASE}/{OTHER}/jobs/{job_id}/renew-lock").status_code == 409
    assert admin.put(f"{BASE}/{AGENT}/jobs/999/renew-lock").status_code == 404
    assert admin.put(f"{BASE}/nobody/jobs/{job_id}/renew-lock").status_code == 404


def test_fail_marks_the_job_as_error_and_releases_it(admin):
    register(admin)
    job_id = add_job(admin)
    claim(admin)

    response = admin.put(
        f"{BASE}/{AGENT}/jobs/{job_id}/fail", json={"error_message": "yt-dlp : 403"}
    )

    assert response.status_code == 200
    job = read_job(admin, job_id)
    assert job.status is ImportStatus.ERROR
    assert job.error_message == "yt-dlp : 403"
    assert (job.assigned_agent_id, job.locked_until) == (None, None)
    assert claim(admin).status_code == 204


def test_fail_requires_a_message_and_ownership(admin):
    register(admin)
    register(admin, agent_id=OTHER, name="autre")
    job_id = add_job(admin)
    claim(admin)

    assert admin.put(f"{BASE}/{AGENT}/jobs/{job_id}/fail", json={}).status_code == 422
    assert (
        admin.put(f"{BASE}/{OTHER}/jobs/{job_id}/fail", json={"error_message": "x"}).status_code
        == 409
    )
    assert read_job(admin, job_id).status is ImportStatus.RUNNING


def test_to_check_flags_the_job_and_releases_it(admin):
    register(admin)
    job_id = add_job(admin)
    claim(admin)

    response = admin.put(
        f"{BASE}/{AGENT}/jobs/{job_id}/to-check",
        json={"error_message": "Durée hors de la fourchette 2-8 minutes"},
    )

    assert response.status_code == 200
    job = read_job(admin, job_id)
    assert job.status is ImportStatus.TO_CHECK
    assert job.error_message == "Durée hors de la fourchette 2-8 minutes"
    assert (job.assigned_agent_id, job.locked_until) == (None, None)
    assert claim(admin).status_code == 204


def test_to_check_requires_a_message_and_ownership(admin):
    register(admin)
    register(admin, agent_id=OTHER, name="autre")
    job_id = add_job(admin)
    claim(admin)

    assert admin.put(f"{BASE}/{AGENT}/jobs/{job_id}/to-check", json={}).status_code == 422
    assert (
        admin.put(
            f"{BASE}/{OTHER}/jobs/{job_id}/to-check", json={"error_message": "x"}
        ).status_code
        == 409
    )
    assert read_job(admin, job_id).status is ImportStatus.RUNNING


def test_job_routes_reject_anonymous(client):
    assert client.post(f"{BASE}/{AGENT}/claim-next").status_code == 401
    assert client.put(f"{BASE}/{AGENT}/jobs/1/renew-lock").status_code == 401
    assert client.put(f"{BASE}/{AGENT}/jobs/1/fail", json={"error_message": "x"}).status_code == 401
    assert (
        client.put(f"{BASE}/{AGENT}/jobs/1/to-check", json={"error_message": "x"}).status_code
        == 401
    )


# --- Maintenance des verrous ------------------------------------------------------


def requeue(client, now):
    return requeue_expired_jobs(client.app.state.session_factory, now)


def test_expired_lock_puts_the_job_back_in_the_queue(admin, clock):
    register(admin)
    job_id = add_job(admin)
    claim(admin)
    # L'agent reste présent : seul le verrou périmé compte.
    clock.advance(admin_agents.JOB_LOCK_SECONDS - 1)
    admin.put(f"{BASE}/{AGENT}/jobs/{job_id}/renew-lock")
    assert requeue(admin, clock.now) == 0

    with admin.app.state.session_factory() as session:
        session.get(ImportJob, job_id).locked_until = clock.now - timedelta(seconds=1)
        session.commit()

    assert requeue(admin, clock.now) == 1
    job = read_job(admin, job_id)
    assert (job.status, job.assigned_agent_id, job.locked_until) == (
        ImportStatus.PENDING,
        None,
        None,
    )
    assert job.attempts == 1


def test_a_silent_agent_loses_its_job_after_five_minutes(admin, clock):
    register(admin)
    job_id = add_job(admin)
    claim(admin)

    clock.advance(admin_agents.AGENT_OFFLINE_SECONDS - 1)
    assert requeue(admin, clock.now) == 0
    assert read_job(admin, job_id).status is ImportStatus.RUNNING

    clock.advance(2)
    assert requeue(admin, clock.now) == 1
    assert read_job(admin, job_id).status is ImportStatus.PENDING


def test_a_beating_agent_keeps_its_job_beyond_the_lock_delay(admin, clock):
    register(admin)
    job_id = add_job(admin)
    claim(admin)
    for _ in range(admin_agents.JOB_LOCK_SECONDS // 10 + 6):
        clock.advance(10)
        admin.put(f"{BASE}/{AGENT}/heartbeat")

    assert requeue(admin, clock.now) == 0
    assert read_job(admin, job_id).status is ImportStatus.RUNNING


def test_maintenance_leaves_server_worker_jobs_alone(admin, clock):
    running = add_job(admin, status=ImportStatus.RUNNING)
    done = add_job(admin, status=ImportStatus.DONE, locked_until=clock.now - timedelta(days=1))

    assert requeue(admin, clock.now + timedelta(days=1)) == 0
    assert read_job(admin, running).status is ImportStatus.RUNNING
    assert read_job(admin, done).status is ImportStatus.DONE


def test_maintenance_loop_requeues_then_stops_on_cancel(admin):
    job_id = add_job(
        admin,
        status=ImportStatus.RUNNING,
        assigned_agent_id=AGENT,
        locked_until=datetime(2000, 1, 1, tzinfo=UTC),
    )

    async def scenario() -> None:
        task = asyncio.create_task(run_maintenance(admin.app.state.session_factory, 0.01))
        await asyncio.sleep(0.3)
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        assert task.done()

    asyncio.run(scenario())

    assert read_job(admin, job_id).status is ImportStatus.PENDING
