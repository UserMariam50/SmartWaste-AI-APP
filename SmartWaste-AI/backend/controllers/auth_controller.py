"""Controleur d'authentification Admin."""
from fastapi import HTTPException
from pydantic import BaseModel, Field

from ..services import auth_service, log_service


class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


def login(db, body: LoginRequest, client_ip: str = "unknown") -> dict:
    rate_key = f"{client_ip}:{body.username.strip().lower()}"
    auth_service.check_login_rate_limit(rate_key)
    user = auth_service.authenticate_admin(body.username, body.password)
    if not user:
        auth_service.record_failed_login(rate_key)
        log_service.log(db, "WARNING", "Echec connexion Admin", step="auth", username=body.username, ip=client_ip)
        raise HTTPException(401, "Identifiants administrateur invalides")
    auth_service.clear_failed_logins(rate_key)
    token, expires_in = auth_service.create_access_token(user["username"], user["role"])
    log_service.log(db, "INFO", "Connexion Admin reussie", step="auth", username=user["username"], ip=client_ip)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": user,
    }


def logout(db, token: str | None, user: dict) -> dict:
    if token:
        auth_service.revoke_token(token, db=db)
    log_service.log(db, "INFO", "Deconnexion Admin", step="auth", username=user.get("sub"))
    return {"status": "logged_out"}
