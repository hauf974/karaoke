from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import require_remote
from ..db import get_session
from ..evening_service import (
    EveningAlreadyOpenError,
    can_still_accept,
    close_evening,
    estimate_queue_end,
    open_evening,
)
from ..models import Evening, QueueStatus
from ..queue import get_open_evening, ordered_queue
from .admin_settings import read_settings

router = APIRouter(
    prefix="/remote/evening",
    tags=["remote"],
    dependencies=[Depends(require_remote)],
)


class EveningState(BaseModel):
    id: int
    session_code: str
    opened_at: datetime
    end_time: datetime | None
    stop_after_current: bool
    estimated_queue_end: datetime
    accepting: bool
    queue_length: int


class OpenPayload(BaseModel):
    end_time: datetime | None = None


class EndTimePayload(BaseModel):
    end_time: datetime | None = None


class StopAfterCurrentPayload(BaseModel):
    enabled: bool


def _state(session: Session, evening: Evening) -> EveningState:
    settings = read_settings(session)
    estimated_end = estimate_queue_end(
        session, evening, inter_song_wait_seconds=settings.inter_song_wait_seconds
    )
    queue_length = sum(
        1 for entry in ordered_queue(session, evening) if entry.status == QueueStatus.WAITING
    )
    return EveningState(
        id=evening.id,
        session_code=evening.session_code,
        opened_at=evening.opened_at,
        end_time=evening.end_time,
        stop_after_current=evening.stop_after_current,
        estimated_queue_end=estimated_end,
        accepting=can_still_accept(evening, estimated_end),
        queue_length=queue_length,
    )


def _require_open_evening(session: Session) -> Evening:
    evening = get_open_evening(session)
    if evening is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Aucune soirée ouverte"
        )
    return evening


@router.get("", response_model=EveningState)
def get_evening(session: Session = Depends(get_session)) -> EveningState:
    return _state(session, _require_open_evening(session))


@router.post("/open", response_model=EveningState, status_code=status.HTTP_201_CREATED)
def post_open(
    payload: OpenPayload, session: Session = Depends(get_session)
) -> EveningState:
    try:
        evening = open_evening(session, end_time=payload.end_time)
    except EveningAlreadyOpenError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Une soirée est déjà ouverte"
        )
    session.commit()
    return _state(session, evening)


@router.post("/close", response_model=EveningState)
def post_close(session: Session = Depends(get_session)) -> EveningState:
    evening = _require_open_evening(session)
    close_evening(evening)
    session.commit()
    return _state(session, evening)


@router.put("/end-time", response_model=EveningState)
def put_end_time(
    payload: EndTimePayload, session: Session = Depends(get_session)
) -> EveningState:
    evening = _require_open_evening(session)
    evening.end_time = payload.end_time
    session.commit()
    return _state(session, evening)


@router.post("/stop-after-current", response_model=EveningState)
def post_stop_after_current(
    payload: StopAfterCurrentPayload, session: Session = Depends(get_session)
) -> EveningState:
    evening = _require_open_evening(session)
    evening.stop_after_current = payload.enabled
    session.commit()
    return _state(session, evening)
