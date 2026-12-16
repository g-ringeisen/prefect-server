"""Write-time ACL checks on request bodies (docs/acl-design.md, sections 3 and 5).

The SQL criteria (`criteria.py`) protect reads and changes of existing rows; this
middleware covers what they cannot see: the ACL tags written by creations and
updates, upserts that would overwrite a deployment the user cannot see, and the
channels reserved to unrestricted roles in phase 1. It refuses (403 / 404); the only
body it rewrites is an ad-hoc flow run of a user with a single ACL tag (tag added).

Without the `manage_acl_tags` scope, a user cannot change the ACL tags of an
existing deployment or flow run, and new objects may only carry the user's own ACL
tags (at least one for a restricted user, or the object would be invisible to them).
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Optional
from uuid import UUID

import sqlalchemy as sa
from prefect.server.database import orm_models as orm, provide_database_interface
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from starlette.websockets import WebSocketClose

from ..scopes import Scope as RbacScope
from .context import AclContext, current_acl, reset_acl, set_acl
from .middleware import app_path

# Phase 1: reserved to unrestricted users (method, first path segment, rest or None = any).
_RESERVED_HTTP = {
    ("POST", "events", "filter"),
    ("GET", "events", "filter/next"),
    ("POST", "automations", ""),
    ("PUT", "automations", None),
    ("PATCH", "automations", None),
    ("DELETE", "automations", None),
}
_RESERVED_HTTP_PREFIXES = {("POST", "events/count-by/")}
_RESERVED_WS = {"events/out", "logs/out", "task_runs/subscriptions/scheduled"}


class AclDenied(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail


def _uuid(value: str) -> Optional[UUID]:
    try:
        return UUID(value)
    except ValueError:
        return None


class AclWriteGuard:
    """Must run after `AclContextMiddleware` (it reads the current ACL)."""

    def __init__(self, app: ASGIApp, tag_prefix: str) -> None:
        self.app = app
        self.prefix = tag_prefix

    # ------------------------------------------------------------------ ASGI --

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        acl = current_acl()
        user_scopes = set(scope["auth"].scopes) if scope.get("auth") is not None else set()
        if acl is None or "admin" in user_scopes or scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        path = app_path(scope).strip("/")
        if scope["type"] == "websocket":
            if not acl.unrestricted and path in _RESERVED_WS:
                await WebSocketClose(code=1008, reason="Forbidden")(scope, receive, send)
                return
            await self.app(scope, receive, send)
            return

        method = scope["method"]
        segments = path.split("/")
        handler = self.handler_for(method, segments)
        reserved = self.is_reserved(method, segments, path)
        if not reserved and handler is None:
            await self.app(scope, receive, send)
            return

        try:
            if reserved and not acl.unrestricted:
                raise AclDenied(403, "Reserved to roles that see every ACL tag.")
            if handler is None:
                await self.app(scope, receive, send)
                return
            body = await _read_body(receive)
            payload = json.loads(body) if body else None
            can_manage = RbacScope.MANAGE_ACL_TAGS.value in user_scopes
            new_payload = await handler(acl, can_manage, segments, payload)
        except AclDenied as exc:
            await JSONResponse({"detail": exc.detail}, status_code=exc.status_code)(scope, receive, send)
            return
        except ValueError:
            # Invalid JSON: let Prefect answer with its own validation error.
            new_payload = None

        if new_payload is not None:
            body = json.dumps(new_payload).encode()
            scope = dict(scope)
            scope["headers"] = [
                (k, v) for k, v in scope["headers"] if k.lower() != b"content-length"
            ] + [(b"content-length", str(len(body)).encode())]
        await self.app(scope, _replay(body, receive), send)

    # -------------------------------------------------------------- routing --

    def is_reserved(self, method: str, segments: list[str], path: str) -> bool:
        head, rest = segments[0], "/".join(segments[1:])
        for m, h, r in _RESERVED_HTTP:
            if m == method and h == head and (r is None or r == rest):
                return True
        return any(m == method and path.startswith(p) for m, p in _RESERVED_HTTP_PREFIXES)

    def handler_for(self, method: str, segments: list[str]):
        match method, segments:
            case "POST", ["deployments"] | ["deployments", ""]:
                return self._create_deployment
            case "PATCH", ["deployments", _]:
                return self._update_deployment
            case "POST", ["deployments", _, "create_flow_run"]:
                return self._run_deployment
            case "POST", ["deployments", _, "create_flow_run", "bulk"]:
                return self._run_deployment_bulk
            case "POST", ["flow_runs"] | ["flow_runs", ""]:
                return self._create_flow_run
            case "PATCH", ["flow_runs", _]:
                return self._update_flow_run
            case "POST", ["task_runs"] | ["task_runs", ""]:
                return self._create_task_run
        return None

    # ---------------------------------------------------------------- rules --

    def _acl_tags(self, tags: Optional[Iterable[str]]) -> frozenset[str]:
        return frozenset(t for t in (tags or []) if isinstance(t, str) and t.startswith(self.prefix))

    def _check_new(self, acl: AclContext, can_manage: bool, tags: frozenset[str], what: str) -> None:
        if can_manage:
            return
        foreign = tags - acl.tags
        if foreign:
            raise AclDenied(403, f"Missing scope manage_acl_tags to set ACL tags {sorted(foreign)} on a {what}.")
        if not acl.unrestricted and not tags:
            raise AclDenied(403, f"A {what} must carry one of your ACL tags: {sorted(acl.tags)}.")

    def _check_change(self, can_manage: bool, old: frozenset[str], new: frozenset[str], what: str) -> None:
        if old != new and not can_manage:
            raise AclDenied(403, f"Missing scope manage_acl_tags to change the ACL tags of a {what}.")

    async def _create_deployment(self, acl, can_manage, segments, payload) -> None:
        # POST /deployments/ is an upsert on (flow_id, name): it may overwrite an existing one.
        if not isinstance(payload, dict):
            return None
        new = self._acl_tags(payload.get("tags"))
        flow_id = _uuid(str(payload.get("flow_id", "")))
        existing = await _deployment_tags(flow_id, payload.get("name")) if flow_id else None
        if existing is None:
            self._check_new(acl, can_manage, new, "deployment")
            return None
        if not acl.unrestricted and not (self._acl_tags(existing) & acl.tags):
            raise AclDenied(404, "Deployment not found.")
        self._check_change(can_manage, self._acl_tags(existing), new, "deployment")
        return None

    async def _update_deployment(self, acl, can_manage, segments, payload) -> None:
        if not isinstance(payload, dict) or "tags" not in payload:
            return None
        deployment_id = _uuid(segments[1])
        existing = await _tags_by_id(orm.Deployment, deployment_id) if deployment_id else None
        if existing is not None:  # not found: Prefect answers 404 (or the criteria hide it)
            self._check_change(can_manage, self._acl_tags(existing), self._acl_tags(payload["tags"]), "deployment")
        return None

    async def _run_deployment(self, acl, can_manage, segments, payload) -> None:
        # Prefect unions the deployment's tags: only the added ACL tags matter.
        if isinstance(payload, dict):
            self._check_added(acl, can_manage, payload.get("tags"))
        return None

    async def _run_deployment_bulk(self, acl, can_manage, segments, payload) -> None:
        for item in payload if isinstance(payload, list) else []:
            if isinstance(item, dict):
                self._check_added(acl, can_manage, item.get("tags"))
        return None

    def _check_added(self, acl: AclContext, can_manage: bool, tags) -> None:
        foreign = self._acl_tags(tags) - acl.tags
        if foreign and not can_manage:
            raise AclDenied(403, f"Missing scope manage_acl_tags to set ACL tags {sorted(foreign)} on a flow run.")

    async def _create_flow_run(self, acl, can_manage, segments, payload) -> Optional[dict]:
        if not isinstance(payload, dict):
            return None
        new = self._acl_tags(payload.get("tags"))
        # Ad-hoc run of a restricted user without ACL tag: add theirs if they have only one.
        if not new and not acl.unrestricted and len(acl.tags) == 1:
            payload = {**payload, "tags": list(payload.get("tags") or []) + list(acl.tags)}
            return payload
        if not new and not acl.unrestricted and len(acl.tags) > 1:
            raise AclDenied(
                403,
                f"Choose the ACL tag of this run, e.g. with tags(\"{sorted(acl.tags)[0]}\"): {sorted(acl.tags)}.",
            )
        self._check_new(acl, can_manage, new, "flow run")
        return None

    async def _update_flow_run(self, acl, can_manage, segments, payload) -> None:
        if not isinstance(payload, dict) or payload.get("tags") is None:
            return None
        flow_run_id = _uuid(segments[1])
        existing = await _tags_by_id(orm.FlowRun, flow_run_id) if flow_run_id else None
        if existing is not None:
            self._check_change(can_manage, self._acl_tags(existing), self._acl_tags(payload["tags"]), "flow run")
        return None

    async def _create_task_run(self, acl, can_manage, segments, payload) -> None:
        if not acl.unrestricted and isinstance(payload, dict) and not payload.get("flow_run_id"):
            raise AclDenied(403, "Task runs outside a flow run are reserved to roles that see every ACL tag.")
        return None


# ------------------------------------------------------------------ lookups --
# Run without ACL filter: the guard needs the real current tags, then decides itself.


async def _tags_by_id(cls: Any, object_id: UUID) -> Optional[list[str]]:
    return await _scalar(sa.select(cls.tags).where(cls.id == object_id))


async def _deployment_tags(flow_id: UUID, name: Any) -> Optional[list[str]]:
    if not isinstance(name, str):
        return None
    return await _scalar(
        sa.select(orm.Deployment.tags).where(orm.Deployment.flow_id == flow_id, orm.Deployment.name == name)
    )


async def _scalar(statement) -> Optional[list[str]]:
    token = set_acl(None)
    try:
        db = provide_database_interface()
        async with db.session_context() as session:
            return (await session.execute(statement)).scalar_one_or_none()
    finally:
        reset_acl(token)


# --------------------------------------------------------------------- body --


async def _read_body(receive: Receive) -> bytes:
    chunks = []
    while True:
        message = await receive()
        if message["type"] != "http.request":
            break
        chunks.append(message.get("body", b""))
        if not message.get("more_body", False):
            break
    return b"".join(chunks)


def _replay(body: bytes, receive: Receive) -> Receive:
    sent = False

    async def replay() -> Message:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await receive()

    return replay
