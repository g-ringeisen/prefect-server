"""ASGI middleware making the user's ACL the current one for the whole request."""
from typing import Optional

from starlette.types import ASGIApp, Receive, Scope, Send

from .context import NOTHING, AclContext, reset_acl, set_acl


def app_path(scope: Scope) -> str:
    # scope["path"] (not the URL) so a spoofed Host header cannot alter the match.
    return scope["path"].removeprefix(scope.get("root_path", ""))


def acl_for_request(scope: Scope) -> Optional[AclContext]:
    """The ACL that applies to the request; None disables the ACL filter.

    Exception (docs/acl-design.md, 6.1): `POST /flows/` creates a flow then reads it
    back; a new flow has no deployment nor run yet, so a restricted user could not
    read it and `prefect deploy` / ad-hoc runs would fail. The route only returns the
    flow whose name the caller gave.
    """
    if scope["type"] == "http" and scope["method"] == "POST" and app_path(scope).rstrip("/") == "/flows":
        return None
    user = scope.get("user")
    if user is None or not user.is_authenticated:
        return NOTHING
    return getattr(user, "acl", None) or NOTHING


class AclContextMiddleware:
    """Must run after authentication (it reads `scope["user"]`)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        token = set_acl(acl_for_request(scope))
        try:
            await self.app(scope, receive, send)
        finally:
            reset_acl(token)
