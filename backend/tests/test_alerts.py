from datetime import timedelta

import pytest

from app.alerts import send_alert
from app.maintenance import NO_AGENT_ALERT_THROTTLE_SECONDS, check_for_alerts
from app.models import ImportJob, ImportStatus, LocalAgent
from app.models.base import utcnow
from tests.conftest import ADMIN_PASSWORD


@pytest.mark.parametrize("channel", ["none", "email", "telegram"])
def test_send_alert_never_raises_without_configuration(settings, channel):
    # `settings` (conftest.py) ne définit aucun secret de messagerie : chaque
    # canal doit se contenter de consigner l'absence de configuration.
    send_alert(settings, channel, "message de test")


@pytest.fixture
def admin(client):
    response = client.post("/api/admin/login", json={"password": ADMIN_PASSWORD})
    assert response.status_code == 200
    return client


def set_alert_channel(admin, channel: str) -> None:
    response = admin.put("/api/admin/settings", json={"alert_channel": channel})
    assert response.status_code == 200


def add_job(
    admin,
    *,
    job_status: ImportStatus = ImportStatus.ERROR,
    error_message: str | None = "échec",
    alerted: bool = False,
) -> int:
    with admin.app.state.session_factory() as session:
        job = ImportJob(
            artist="Artiste",
            title="Titre",
            status=job_status,
            error_message=error_message,
            alerted=alerted,
        )
        session.add(job)
        session.commit()
        return job.id


def test_no_alert_when_channel_is_none(admin):
    add_job(admin)
    sent: list[str] = []
    check_for_alerts(admin.app.state.session_factory, send=sent.append)
    assert sent == []


def test_alerts_once_for_a_failing_job(admin):
    set_alert_channel(admin, "telegram")
    add_job(admin, job_status=ImportStatus.ERROR, error_message="yt-dlp : 403")

    sent: list[str] = []
    check_for_alerts(admin.app.state.session_factory, send=sent.append)
    assert len(sent) == 1
    assert "403" in sent[0]

    sent.clear()
    check_for_alerts(admin.app.state.session_factory, send=sent.append)
    assert sent == []


def test_alerts_for_a_to_check_job(admin):
    set_alert_channel(admin, "telegram")
    add_job(admin, job_status=ImportStatus.TO_CHECK, error_message="durée hors limites")

    sent: list[str] = []
    check_for_alerts(admin.app.state.session_factory, send=sent.append)
    assert len(sent) == 1
    assert "durée hors limites" in sent[0]


def test_does_not_alert_jobs_already_alerted(admin):
    set_alert_channel(admin, "telegram")
    add_job(admin, job_status=ImportStatus.ERROR, alerted=True)

    sent: list[str] = []
    check_for_alerts(admin.app.state.session_factory, send=sent.append)
    assert sent == []


def test_alerts_when_no_agent_is_online_with_pending_jobs(admin):
    set_alert_channel(admin, "telegram")
    with admin.app.state.session_factory() as session:
        session.add(ImportJob(artist="A", title="T", status=ImportStatus.PENDING))
        session.commit()

    sent: list[str] = []
    check_for_alerts(admin.app.state.session_factory, send=sent.append)
    assert len(sent) == 1
    assert "aucun agent" in sent[0]


def test_no_alert_when_an_agent_is_online(admin):
    set_alert_channel(admin, "telegram")
    now = utcnow()
    with admin.app.state.session_factory() as session:
        session.add(ImportJob(artist="A", title="T", status=ImportStatus.PENDING))
        session.add(LocalAgent(id="agent-1", name="Portable", first_seen=now, last_seen=now))
        session.commit()

    sent: list[str] = []
    check_for_alerts(admin.app.state.session_factory, now=now, send=sent.append)
    assert sent == []


def test_no_alert_without_pending_jobs(admin):
    set_alert_channel(admin, "telegram")
    sent: list[str] = []
    check_for_alerts(admin.app.state.session_factory, send=sent.append)
    assert sent == []


def test_no_agent_alert_is_throttled_then_fires_again(admin):
    set_alert_channel(admin, "telegram")
    with admin.app.state.session_factory() as session:
        session.add(ImportJob(artist="A", title="T", status=ImportStatus.PENDING))
        session.commit()
    now = utcnow()

    sent: list[str] = []
    check_for_alerts(admin.app.state.session_factory, now=now, send=sent.append)
    assert len(sent) == 1

    sent.clear()
    check_for_alerts(
        admin.app.state.session_factory, now=now + timedelta(minutes=5), send=sent.append
    )
    assert sent == []

    sent.clear()
    check_for_alerts(
        admin.app.state.session_factory,
        now=now + timedelta(seconds=NO_AGENT_ALERT_THROTTLE_SECONDS + 1),
        send=sent.append,
    )
    assert len(sent) == 1
