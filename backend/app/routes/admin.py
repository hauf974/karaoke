from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from ..auth import (
    login_session,
    logout_session,
    require_admin,
    verify_password,
)
from ..config import Settings, get_settings

router = APIRouter(prefix="/admin", tags=["admin"])


class LoginPayload(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(
    payload: LoginPayload,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    if payload.username != settings.admin_user or not verify_password(
        payload.password, settings.admin_password_hash
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    login_session(request, "admin", payload.username)
    return {"user": payload.username}


@router.post("/logout")
def logout(request: Request) -> dict[str, bool]:
    logout_session(request)
    return {"ok": True}


@router.get("/me")
def me(user: str = Depends(require_admin)) -> dict[str, str]:
    return {"user": user, "role": "admin"}
