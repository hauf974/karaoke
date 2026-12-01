from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect, status
from pydantic import ValidationError

from ..auth import require_any_role, websocket_role
from ..playback import PlaybackHub, PlaybackState, parse_command

router = APIRouter(prefix="/playback", tags=["playback"])


@router.get("", response_model=PlaybackState, dependencies=[Depends(require_any_role)])
def get_playback_state(request: Request) -> PlaybackState:
    hub: PlaybackHub = request.app.state.playback
    return hub.snapshot()


@router.websocket("/ws")
async def playback_ws(websocket: WebSocket) -> None:
    if not websocket_role(websocket):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    hub: PlaybackHub = websocket.app.state.playback
    await hub.connect(websocket)
    try:
        while True:
            raw = await websocket.receive_json()
            try:
                command = parse_command(raw)
            except ValidationError:
                continue  # commande mal formée : ignorée, la connexion reste ouverte
            await hub.apply_command(command, sender=websocket)
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(websocket)
