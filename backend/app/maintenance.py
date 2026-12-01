import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import exists, or_, update
from sqlalchemy.orm import Session, sessionmaker

from .evening_service import close_expired_evenings
from .models import ImportJob, ImportStatus, LocalAgent
from .models.base import utcnow
from .routes.admin_agents import AGENT_OFFLINE_SECONDS

MAINTENANCE_INTERVAL_SECONDS = 60

log = logging.getLogger("app.maintenance")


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
        except Exception:
            log.exception("event=maintenance_failed")
        await asyncio.sleep(interval_seconds)
