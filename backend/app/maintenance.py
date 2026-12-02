import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from .alerts import send_alert
from .config import get_settings
from .evening_service import close_expired_evenings
from .models import ImportJob, ImportStatus, KeyValue, LocalAgent
from .models.base import utcnow
from .routes.admin_agents import AGENT_OFFLINE_SECONDS, is_online
from .routes.admin_settings import read_settings

MAINTENANCE_INTERVAL_SECONDS = 60
# Pas plus d'une alerte « aucun agent connecté » toutes les trente minutes :
# la situation ne change pas assez vite pour justifier une alerte par minute.
NO_AGENT_ALERT_THROTTLE_SECONDS = 1800
_NO_AGENT_ALERT_KEY = "no_agent_alert_at"
_ALERTABLE_STATUSES = (ImportStatus.ERROR, ImportStatus.TO_CHECK)

log = logging.getLogger("app.maintenance")

SendAlert = Callable[[str], None]


def requeue_expired_jobs(
    session_factory: sessionmaker[Session], now: datetime | None = None
) -> int:
    """Remet en attente les demandes dont l'agent a disparu ou dont le verrou a expiré."""
    now = now or utcnow()
    agent_alive = exists().where(
        LocalAgent.id == ImportJob.assigned_agent_id,
        LocalAgent.last_seen >= now - timedelta(seconds=AGENT_OFFLINE_SECONDS),
    )
    statement = (
        update(ImportJob)
        .where(ImportJob.status == ImportStatus.RUNNING)
        .where(ImportJob.assigned_agent_id.is_not(None))
        .where(or_(ImportJob.locked_until < now, ~agent_alive))
        .values(
            status=ImportStatus.PENDING,
            assigned_agent_id=None,
            locked_until=None,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    with session_factory() as session:
        count = session.execute(statement).rowcount
        session.commit()
    return count


def check_for_alerts(
    session_factory: sessionmaker[Session],
    *,
    now: datetime | None = None,
    send: SendAlert | None = None,
) -> None:
    """Canal d'alerte (section 6.4) : demandes en erreur ou à vérifier jamais

    signalées, et absence d'agent connecté alors que des demandes attendent.
    `send` est injectable pour les tests ; en production, construit l'envoi
    réel à partir du réglage de canal actif et des secrets de l'environnement.
    """
    now = now or utcnow()
    with session_factory() as session:
        settings = read_settings(session)
        if settings.alert_channel == "none":
            return
        if send is None:
            env = get_settings()
            channel = settings.alert_channel
            send = lambda message: send_alert(env, channel, message)  # noqa: E731

        failing_jobs = session.scalars(
            select(ImportJob).where(
                ImportJob.status.in_(_ALERTABLE_STATUSES), ImportJob.alerted.is_(False)
            )
        ).all()
        if failing_jobs:
            lines = [
                f"- {job.artist or job.youtube_url} ({job.status.value}) : "
                f"{job.error_message or 'sans détail'}"
                for job in failing_jobs
            ]
            send("Karaoké LTN : demandes en erreur ou à vérifier\n" + "\n".join(lines))
            for job in failing_jobs:
                job.alerted = True

        pending_count = session.scalar(
            select(func.count()).where(ImportJob.status == ImportStatus.PENDING)
        )
        if pending_count:
            agents = session.scalars(select(LocalAgent)).all()
            if not any(is_online(agent, now) for agent in agents):
                last_alert = session.get(KeyValue, _NO_AGENT_ALERT_KEY)
                throttled = last_alert is not None and (
                    now - datetime.fromisoformat(last_alert.value)
                    < timedelta(seconds=NO_AGENT_ALERT_THROTTLE_SECONDS)
                )
                if not throttled:
                    send(
                        f"Karaoké LTN : {pending_count} demande(s) en attente, "
                        "aucun agent de traitement connecté."
                    )
                    session.merge(KeyValue(key=_NO_AGENT_ALERT_KEY, value=now.isoformat()))

        session.commit()


async def run_maintenance(
    session_factory: sessionmaker[Session],
    interval_seconds: float = MAINTENANCE_INTERVAL_SECONDS,
) -> None:
    while True:
        try:
            count = await asyncio.to_thread(requeue_expired_jobs, session_factory)
            if count:
                log.info("event=jobs_requeued count=%d", count)
            closed = await asyncio.to_thread(close_expired_evenings, session_factory)
            if closed:
                log.info("event=evenings_closed count=%d", closed)
            await asyncio.to_thread(check_for_alerts, session_factory)
        except Exception:
            log.exception("event=maintenance_failed")
        await asyncio.sleep(interval_seconds)
