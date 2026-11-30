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
    password: str


@router.post("/login")
def login(
    payload: LoginPayload,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    if not verify_password(payload.password, settings.admin_password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    login_session(request, "admin")
    return {"role": "admin"}


@router.post("/logout")
def logout(request: Request) -> dict[str, bool]:
    logout_session(request)
    return {"ok": True}


@router.get("/me")
def me(_: None = Depends(require_admin)) -> dict[str, str]:
    return {"role": "admin"}
