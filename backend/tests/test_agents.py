from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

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
