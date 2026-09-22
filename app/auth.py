"""Small API-key authentication and role checks for deployments of this demo."""

import json
import secrets
from dataclasses import dataclass

from fastapi import Header, HTTPException, status

from app.config import AUTH_ENABLED, AUTH_USERS_JSON


@dataclass(frozen=True)
class Principal:
    username: str
    role: str


def _configured_users() -> dict:
    try:
        users = json.loads(AUTH_USERS_JSON)
    except json.JSONDecodeError as exc:
        raise RuntimeError("AUTH_USERS_JSON must be valid JSON.") from exc
    if not isinstance(users, dict):
        raise RuntimeError("AUTH_USERS_JSON must be a JSON object.")
    return users


def principal_from_api_key(api_key: str | None) -> Principal | None:
    if not AUTH_ENABLED:
        return Principal(username="local-development", role="admin")
    for username, details in _configured_users().items():
        if not isinstance(details, dict):
            continue
        key = details.get("api_key")
        role = details.get("role")
        if isinstance(key, str) and isinstance(role, str) and api_key and secrets.compare_digest(key, api_key):
            return Principal(username=username, role=role)
    return None


def current_principal(x_api_key: str | None = Header(default=None)) -> Principal:
    principal = principal_from_api_key(x_api_key)
    if principal is not None:
        return principal
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Valid X-API-Key required.")


def require_roles(*allowed_roles: str):
    def dependency(x_api_key: str | None = Header(default=None)) -> Principal:
        principal = current_principal(x_api_key)
        if principal.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role for this action.")
        return principal
    return dependency
