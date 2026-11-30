from typing import Literal

from fastapi import HTTPException, Request, status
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


def login_session(request: Request, role: Role, username: str) -> None:
    request.session["role"] = role
    request.session["user"] = username


def logout_session(request: Request) -> None:
    request.session.clear()


def _require(request: Request, expected: Role) -> str:
    role = request.session.get("role")
    user = request.session.get("user")
    if role != expected or not isinstance(user, str):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user


def require_admin(request: Request) -> str:
    return _require(request, "admin")


def require_remote(request: Request) -> str:
    return _require(request, "remote")
