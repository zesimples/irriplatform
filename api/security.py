from __future__ import annotations

from fastapi import Depends, Header, HTTPException

from core.config import settings
from core.security import ActorContext, ensure_farm_scope, normalize_role, resolve_farm_scope, role_allows


def get_actor_context(
    x_actor_id: str | None = Header(default=None, alias='X-Actor-Id'),
    x_role: str | None = Header(default=None, alias='X-Role'),
    x_farm_id: str | None = Header(default=None, alias='X-Farm-Id'),
) -> ActorContext:
    if not settings.auth_enabled:
        # local/dev bypass mode
        return ActorContext(actor_id=x_actor_id or 'dev-bypass', role='admin', farm_id=x_farm_id)

    if not x_actor_id:
        raise HTTPException(status_code=401, detail='Missing X-Actor-Id header')
    if not x_role:
        raise HTTPException(status_code=401, detail='Missing X-Role header')

    raw_role = x_role.strip().lower()
    if raw_role not in {'viewer', 'manager', 'admin'}:
        raise HTTPException(status_code=401, detail='Invalid role')
    role = normalize_role(raw_role)

    if role != 'admin' and not x_farm_id:
        raise HTTPException(status_code=403, detail='X-Farm-Id required for non-admin roles')

    return ActorContext(actor_id=x_actor_id, role=role, farm_id=x_farm_id)


def require_roles(*allowed_roles: str):
    def _dep(actor: ActorContext = Depends(get_actor_context)) -> ActorContext:
        if not role_allows(actor.role, allowed_roles):
            raise HTTPException(status_code=403, detail='Insufficient role')
        return actor

    return _dep


def enforce_actor_farm_scope(actor: ActorContext, farm_id: str | None) -> None:
    try:
        ensure_farm_scope(actor, farm_id, auth_enabled=settings.auth_enabled)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def scoped_farm_id(actor: ActorContext, requested_farm_id: str | None) -> str | None:
    try:
        return resolve_farm_scope(actor, requested_farm_id, auth_enabled=settings.auth_enabled)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
