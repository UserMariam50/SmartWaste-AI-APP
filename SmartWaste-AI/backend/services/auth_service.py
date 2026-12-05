"""Service d'authentification Admin : PBKDF2-SHA256, token HMAC-SHA256, revocation persistante et anti-bruteforce."""
import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import os
import secrets
import time

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .. import config
from ..nosql.connection import get_db

logger = logging.getLogger("smartwaste.auth")
_EPHEMERAL_SECRET = secrets.token_urlsafe(32)
_REVOKED_JTIS: set[str] = set()
_FAILED_LOGINS: dict[str, list[float]] = {}
_bearer = HTTPBearer(auto_error=False)


def _secret_key() -> bytes:
    val = os.getenv("AUTH_SECRET_KEY") or config.AUTH_SECRET_KEY
    if not val:
        logger.warning("AUTH_SECRET_KEY absent : utilisation d'une cle ephemere de session")
        val = _EPHEMERAL_SECRET
    return val.encode("utf-8")


def hash_password(password: str, salt: str | None = None) -> str:
    """Genere une empreinte PBKDF2-SHA256 au format pbkdf2_sha256$salt$hex."""
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(plain: str) -> bool:
    configured_hash = os.getenv("ADMIN_PASSWORD_HASH") or config.ADMIN_PASSWORD_HASH
    if configured_hash:
        try:
            algo, salt, expected = configured_hash.split("$", 2)
            if algo != "pbkdf2_sha256":
                return False
            computed = hashlib.pbkdf2_hmac(
                "sha256", plain.encode("utf-8"), salt.encode("utf-8"), 120_000
            ).hex()
            return hmac.compare_digest(computed, expected)
        except ValueError:
            return False

    configured_plain = os.getenv("ADMIN_PASSWORD") or config.ADMIN_PASSWORD
    if not configured_plain:
        return False
    return hmac.compare_digest(plain, configured_plain)


def is_admin_configured() -> bool:
    return bool(
        (os.getenv("ADMIN_PASSWORD_HASH") or config.ADMIN_PASSWORD_HASH)
        or (os.getenv("ADMIN_PASSWORD") or config.ADMIN_PASSWORD)
    )


def _prune_attempts(key: str, now: float) -> list[float]:
    window = int(os.getenv("AUTH_LOCKOUT_SECONDS") or config.AUTH_LOCKOUT_SECONDS)
    attempts = [ts for ts in _FAILED_LOGINS.get(key, []) if now - ts < window]
    if attempts:
        _FAILED_LOGINS[key] = attempts
    else:
        _FAILED_LOGINS.pop(key, None)
    return attempts


def check_login_rate_limit(key: str) -> None:
    max_attempts = int(os.getenv("AUTH_MAX_FAILED_ATTEMPTS") or config.AUTH_MAX_FAILED_ATTEMPTS)
    if max_attempts <= 0:
        return
    attempts = _prune_attempts(key, time.time())
    if len(attempts) >= max_attempts:
        raise HTTPException(429, "Trop de tentatives de connexion echouees. Reessayez plus tard.")


def record_failed_login(key: str) -> None:
    now = time.time()
    attempts = _prune_attempts(key, now)
    attempts.append(now)
    _FAILED_LOGINS[key] = attempts


def clear_failed_logins(key: str) -> None:
    _FAILED_LOGINS.pop(key, None)


def reset_auth_state() -> None:
    """Reinitialise les caches memoire (utile pour l'isolation des tests)."""
    _REVOKED_JTIS.clear()
    _FAILED_LOGINS.clear()


def authenticate_admin(username: str, password: str) -> dict | None:
    expected_user = os.getenv("ADMIN_USERNAME") or config.ADMIN_USERNAME
    if not is_admin_configured():
        raise HTTPException(
            503,
            "Authentification non configuree : definissez ADMIN_PASSWORD ou ADMIN_PASSWORD_HASH dans .env",
        )
    if not hmac.compare_digest(username.strip(), expected_user):
        return None
    if not verify_password(password):
        return None
    return {"username": expected_user, "role": "admin"}


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    pad = "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def create_access_token(username: str, role: str = "admin") -> tuple[str, int]:
    ttl_min = int(os.getenv("AUTH_TOKEN_EXPIRE_MINUTES") or config.AUTH_TOKEN_EXPIRE_MINUTES)
    now = int(time.time())
    exp = now + ttl_min * 60
    payload = {
        "sub": username,
        "role": role,
        "iat": now,
        "exp": exp,
        "jti": secrets.token_hex(12),
    }
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64e(hmac.new(_secret_key(), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}", ttl_min * 60


def _is_jti_revoked(jti: str | None, db=None) -> bool:
    if not jti:
        return False
    if jti in _REVOKED_JTIS:
        return True
    if db is not None:
        try:
            if db.revoked_tokens.find_one({"jti": jti}, {"_id": 1}):
                _REVOKED_JTIS.add(jti)
                return True
        except Exception:
            logger.debug("Verification revocation MongoDB ignoree", exc_info=True)
    return False


def decode_token(token: str, db=None) -> dict:
    try:
        body, sig = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(401, "Format de jeton invalide") from exc

    expected = _b64e(hmac.new(_secret_key(), body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise HTTPException(401, "Signature de jeton invalide")

    try:
        payload = json.loads(_b64d(body).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(401, "Jeton illisible") from exc

    if _is_jti_revoked(payload.get("jti"), db=db):
        raise HTTPException(401, "Session revoquee, veuillez vous reconnecter")
    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(401, "Session expiree, veuillez vous reconnecter")
    return payload


def revoke_token(token: str, db=None) -> None:
    try:
        payload = decode_token(token, db=db)
        jti = payload.get("jti")
        if jti:
            _REVOKED_JTIS.add(jti)
            if db is not None:
                exp_ts = int(payload.get("exp", time.time()))
                db.revoked_tokens.update_one(
                    {"jti": jti},
                    {
                        "$setOnInsert": {
                            "jti": jti,
                            "expires_at": datetime.fromtimestamp(exp_ts, tz=timezone.utc),
                        }
                    },
                    upsert=True,
                )
    except HTTPException:
        pass


def auth_required() -> bool:
    raw = os.getenv("AUTH_REQUIRED")
    if raw is not None:
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return bool(config.AUTH_REQUIRED)


def require_admin(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    """Dependance FastAPI : exige un jeton Admin valide lorsque AUTH_REQUIRED=true."""
    if not auth_required():
        return {"sub": "admin_dev", "role": "admin", "auth_required": False}
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(401, "Authentification Admin requise (Bearer token)")
    payload = decode_token(creds.credentials, db=get_db())
    if payload.get("role") != "admin":
        raise HTTPException(403, "Droits administrateur requis")
    return payload
