from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..controllers import auth_controller
from ..nosql.connection import get_db
from ..services.auth_service import is_admin_configured, require_admin

router = APIRouter(prefix="/auth", tags=["Authentification Admin"])
_bearer = HTTPBearer(auto_error=False)


@router.get("/status")
def auth_status():
    return {"configured": is_admin_configured()}


@router.post("/login")
def login(body: auth_controller.LoginRequest, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    return auth_controller.login(get_db(), body, client_ip=client_ip)


@router.get("/me")
def me(user: dict = Depends(require_admin)):
    return {"username": user.get("sub"), "role": user.get("role"), "exp": user.get("exp")}


@router.post("/logout")
def logout(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    user: dict = Depends(require_admin),
):
    return auth_controller.logout(get_db(), creds.credentials if creds else None, user)
