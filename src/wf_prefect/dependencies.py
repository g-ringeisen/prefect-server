"""FastAPI dependency overrides for the Prefect API (object provenance)."""
from base64 import b64decode
from typing import Optional
from uuid import UUID

from fastapi import Request
from prefect.server import schemas


def _decode_automation_name(name: str) -> Optional[str]:
    """Decode the base64 automation name sent by Prefect; None if it is not valid base64."""
    try:
        return b64decode(name.encode()).decode()
    except Exception:
        return None


def _automation(request: Request) -> Optional[tuple[UUID, str]]:
    """(id, raw base64 name) from the Prefect-Automation-* headers, if both are valid."""
    raw_id = request.headers.get("prefect-automation-id")
    name = request.headers.get("prefect-automation-name")
    if not (raw_id and name):
        return None
    try:
        return UUID(raw_id), name
    except ValueError:
        return None


def _request_user(request: Request) -> Optional[tuple[UUID, str]]:
    """(id, name) of the user set by the authentication middleware, if authenticated."""
    user = request.scope.get("user")
    if user is None or not user.is_authenticated:
        return None
    try:
        return UUID(user.identity), user.display_name
    except ValueError:
        return None


def _header_user(request: Request) -> Optional[tuple[UUID, str]]:
    """(id, name) from the unauthenticated X-User-Id / X-User-Name headers."""
    raw_id = request.headers.get("x-user-id")
    name = request.headers.get("x-user-name")
    if not (raw_id and name):
        return None
    try:
        return UUID(raw_id), name
    except ValueError:
        return None


async def custom_get_created_by(request: Request) -> Optional[schemas.core.CreatedBy]:
    """Provenance to use when creating objects during this API call.
    Order: Prefect automation, authenticated user, X-User-* headers."""
    automation = _automation(request)
    if automation:
        display_value = _decode_automation_name(automation[1])
        if display_value:
            return schemas.core.CreatedBy(
                id=automation[0],
                type="AUTOMATION",
                display_value=display_value,
            )
    user = _request_user(request)
    if user:
        return schemas.core.CreatedBy(id=user[0], type="USER", display_value=user[1])
    header_user = _header_user(request)
    if header_user:
        return schemas.core.CreatedBy(
            id=header_user[0],
            type="USER",
            display_value=header_user[1],
        )
    return None


async def custom_get_updated_by(request: Request) -> Optional[schemas.core.UpdatedBy]:
    """Provenance to use when updating objects during this API call.
    Order: Prefect automation, authenticated user, X-User-* headers."""
    automation = _automation(request)
    if automation:
        return schemas.core.UpdatedBy(
            id=automation[0],
            type="AUTOMATION",
            # Same decoding as created_by; fall back to the raw value if not base64.
            display_value=_decode_automation_name(automation[1]) or automation[1],
        )
    user = _request_user(request)
    if user:
        return schemas.core.UpdatedBy(id=user[0], type="USER", display_value=user[1])
    header_user = _header_user(request)
    if header_user:
        return schemas.core.UpdatedBy(
            id=header_user[0],
            type="USER",
            display_value=header_user[1],
        )
    return None
