import asyncio
from typing import Annotated, Literal

from fastapi import WebSocket
from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy.orm import Session, sessionmaker

from .models import KeyValue

SEMITONES_MIN, SEMITONES_MAX = -10, 10
SPEED_MIN, SPEED_MAX, SPEED_STEP = 0.7, 1.3, 0.05


def quantize_speed(value: float) -> float:
    steps = round((value - 1.0) / SPEED_STEP)
    return round(min(max(1.0 + steps * SPEED_STEP, SPEED_MIN), SPEED_MAX), 2)


class PlaybackState(BaseModel):
    track_id: int | None = None
    playing: bool = False
    position_seconds: float = 0.0
    vocal_volume: float = 0.0
    semitones: int = 0
    speed: float = 1.0
    audio_effects_enabled: bool = False
    revision: int = 0


class LoadCommand(BaseModel):
    type: Literal["load"] = "load"
    track_id: int


class PlayCommand(BaseModel):
    type: Literal["play"] = "play"


class PauseCommand(BaseModel):
    type: Literal["pause"] = "pause"


class SeekCommand(BaseModel):
    type: Literal["seek"] = "seek"
    position_seconds: float = Field(ge=0)


class SettingsCommand(BaseModel):
    type: Literal["settings"] = "settings"
    vocal_volume: float | None = Field(default=None, ge=0, le=1)
    semitones: int | None = Field(default=None, ge=SEMITONES_MIN, le=SEMITONES_MAX)
    speed: float | None = Field(default=None, ge=SPEED_MIN, le=SPEED_MAX)


class ProgressCommand(BaseModel):
    type: Literal["progress"] = "progress"
    position_seconds: float = Field(ge=0)


class StopCommand(BaseModel):
    type: Literal["stop"] = "stop"


Command = Annotated[
    LoadCommand | PlayCommand | PauseCommand | SeekCommand | SettingsCommand | ProgressCommand | StopCommand,
    Field(discriminator="type"),
]

_COMMAND_ADAPTER: TypeAdapter[Command] = TypeAdapter(Command)


def parse_command(raw: dict) -> Command:
    return _COMMAND_ADAPTER.validate_python(raw)


class PlaybackHub:
    """État de lecture partagé entre la télécommande et l'écran. En mémoire, non persisté :

    la soirée (jalon 4) apportera la persistance qui survit à un redémarrage.
    """

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._state = PlaybackState()
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    def _effects_enabled(self) -> bool:
        with self._session_factory() as session:
            row = session.get(KeyValue, "audio_effects_enabled")
            return row is not None and row.value == "true"

    def snapshot(self) -> PlaybackState:
        return self._state.model_copy(update={"audio_effects_enabled": self._effects_enabled()})

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)
        await websocket.send_json(self.snapshot().model_dump())

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    def _mutate(self, command: Command) -> None:
        state = self._state
        if isinstance(command, LoadCommand):
            state.track_id = command.track_id
            state.playing = False
            state.position_seconds = 0.0
            # Chaque nouvelle chanson repart en instrumental pur (section 8).
            state.vocal_volume = 0.0
        elif isinstance(command, PlayCommand):
            state.playing = True
        elif isinstance(command, PauseCommand):
            state.playing = False
        elif isinstance(command, SeekCommand):
            state.position_seconds = command.position_seconds
        elif isinstance(command, SettingsCommand):
            if command.vocal_volume is not None:
                state.vocal_volume = command.vocal_volume
            if command.semitones is not None:
                state.semitones = command.semitones
            if command.speed is not None:
                state.speed = quantize_speed(command.speed)
        elif isinstance(command, ProgressCommand):
            state.position_seconds = command.position_seconds
        elif isinstance(command, StopCommand):
            state.track_id = None
            state.playing = False
            state.position_seconds = 0.0

    async def apply_command(self, command: Command, *, sender: WebSocket | None) -> None:
        """``sender`` est ``None`` pour une commande émise côté serveur (bloc

        avance de file, jalon 4), pas depuis une connexion de télécommande.
        """
        async with self._lock:
            self._mutate(command)
            self._state.revision += 1
            payload = self.snapshot().model_dump()
            exclude = sender if isinstance(command, ProgressCommand) else None
            stale = []
            for connection in self._connections:
                if connection is exclude:
                    continue
                try:
                    await connection.send_json(payload)
                except Exception:
                    stale.append(connection)
            for connection in stale:
                self._connections.discard(connection)
