from typing import Literal

from fastapi import HTTPException, Request, WebSocket, status
from passlib.context import CryptContext

Role = Literal["admin", "remote"]

_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain: str, hashed: str) -> bool:
    if not plain or not hashed:
        return False
    try:
        return _pwd.verify(plain, hashed)
    except ValueError:
        return False


def hash_password(plain: str) -> str:
    return _pwd.hash(plain)


def login_session(request: Request, role: Role) -> None:
    request.session["role"] = role


def logout_session(request: Request) -> None:
    request.session.clear()


def _require(request: Request, expected: Role) -> None:
    if request.session.get("role") != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)


def require_admin(request: Request) -> None:
    _require(request, "admin")


def require_remote(request: Request) -> None:
    _require(request, "remote")


def require_any_role(request: Request) -> None:
    """Accepte une session admin ou télécommande : pour les routes lues par les deux."""
    if request.session.get("role") not in ("admin", "remote"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)


def websocket_role(websocket: WebSocket) -> bool:
    """Vrai si la session de cette connexion WebSocket est admin ou télécommande."""
    return websocket.session.get("role") in ("admin", "remote")
