from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..db import get_session
from ..models import ImportJob, ImportStatus, LocalAgent
from ..models.base import utcnow

AGENT_OFFLINE_SECONDS = 300
JOB_LOCK_SECONDS = 600

router = APIRouter(
    prefix="/admin/local-agents",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)

AgentId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class AgentRegister(BaseModel):
    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class AgentRead(BaseModel):
    id: str
    name: str
    first_seen: datetime
    last_seen: datetime
    online: bool


def is_online(agent: LocalAgent, now: datetime) -> bool:
    return agent.last_seen >= now - timedelta(seconds=AGENT_OFFLINE_SECONDS)


def to_read(agent: LocalAgent, now: datetime) -> AgentRead:
    return AgentRead(
        id=agent.id,
        name=agent.name,
        first_seen=agent.first_seen,
        last_seen=agent.last_seen,
        online=is_online(agent, now),
    )


def get_agent_or_404(session: Session, agent_id: str) -> LocalAgent:
    agent = session.get(LocalAgent, agent_id)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Agent non enregistré")
    return agent


def release_jobs_of(session: Session, agent_id: str) -> None:
    session.execute(
        update(ImportJob)
        .where(ImportJob.assigned_agent_id == agent_id)
        .where(ImportJob.status == ImportStatus.RUNNING)
        .values(
            status=ImportStatus.PENDING,
            assigned_agent_id=None,
            locked_until=None,
            updated_at=utcnow(),
        )
    )


@router.post("/register", response_model=AgentRead)
def register(payload: AgentRegister, session: Session = Depends(get_session)) -> AgentRead:
    now = utcnow()
    agent = session.get(LocalAgent, payload.id)
    if agent is None:
        agent = LocalAgent(id=payload.id, name=payload.name, first_seen=now, last_seen=now)
        session.add(agent)
    else:
        agent.name = payload.name
        agent.last_seen = now
    session.commit()
    return to_read(agent, now)


@router.put("/{agent_id}/heartbeat", response_model=AgentRead)
def heartbeat(agent_id: AgentId, session: Session = Depends(get_session)) -> AgentRead:
    agent = get_agent_or_404(session, agent_id)
    now = utcnow()
    agent.last_seen = now
    # Un agent vivant garde ses demandes : le verrou ne tombe que s'il disparaît.
    session.execute(
        update(ImportJob)
        .where(ImportJob.assigned_agent_id == agent_id)
        .where(ImportJob.status == ImportStatus.RUNNING)
        .values(locked_until=now + timedelta(seconds=JOB_LOCK_SECONDS))
    )
    session.commit()
    return to_read(agent, now)


@router.post("/{agent_id}/unregister", status_code=status.HTTP_204_NO_CONTENT)
def unregister(agent_id: AgentId, session: Session = Depends(get_session)) -> None:
    release_jobs_of(session, agent_id)
    agent = session.get(LocalAgent, agent_id)
    if agent is not None:
        session.delete(agent)
    session.commit()


@router.get("", response_model=list[AgentRead])
def list_agents(session: Session = Depends(get_session)) -> list[AgentRead]:
    now = utcnow()
    agents = session.scalars(select(LocalAgent).order_by(LocalAgent.last_seen.desc()))
    return [to_read(agent, now) for agent in agents]
