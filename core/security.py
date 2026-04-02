from __future__ import annotations

from dataclasses import dataclass

ROLE_LEVELS = {
    'viewer': 10,
    'manager': 20,
    'admin': 30,
}


@dataclass(frozen=True)
class ActorContext:
    actor_id: str
    role: str
    farm_id: str | None = None


def normalize_role(role: str | None) -> str:
    if role is None:
        return 'viewer'
    r = role.strip().lower()
    return r if r in ROLE_LEVELS else 'viewer'


def role_allows(actor_role: str, required_roles: tuple[str, ...] | list[str] | set[str]) -> bool:
    actor = ROLE_LEVELS.get(normalize_role(actor_role), 0)
    required = [ROLE_LEVELS.get(normalize_role(r), 999) for r in required_roles]
    return actor >= min(required) if required else True


def ensure_farm_scope(actor: ActorContext, target_farm_id: str | None, *, auth_enabled: bool) -> None:
    if not auth_enabled:
        return
    if normalize_role(actor.role) == 'admin':
        return
    if not actor.farm_id:
        raise PermissionError('Actor is missing farm scope')
    if target_farm_id and actor.farm_id != target_farm_id:
        raise PermissionError('Forbidden farm scope')


def resolve_farm_scope(actor: ActorContext, requested_farm_id: str | None, *, auth_enabled: bool) -> str | None:
    if not auth_enabled:
        return requested_farm_id

    role = normalize_role(actor.role)
    if role == 'admin':
        return requested_farm_id

    if not actor.farm_id:
        raise PermissionError('Actor is missing farm scope')

    if requested_farm_id and requested_farm_id != actor.farm_id:
        raise PermissionError('Forbidden farm scope')

    return actor.farm_id
