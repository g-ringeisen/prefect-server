"""ASGI middleware enforcing the route scopes (see api_scopes.py)."""
from starlette.responses import JSONResponse
from starlette.websockets import WebSocketClose
from starlette.types import ASGIApp, Receive, Scope, Send

from .api_scopes import resolve_api_scope


class AuthorizationMiddleware:
    """Must run after Starlette's AuthenticationMiddleware (it reads `scope["auth"]`).

    - public route (empty scope list)  -> allowed
    - user has the `admin` scope       -> allowed
    - user has at least one of the route scopes -> allowed
    - not authenticated                -> 401
    - authenticated without the scope  -> 403

    WebSockets are checked on the handshake (`Authorization` header, resolved by the
    authentication middleware) with the `__WS__` entry of the route tree; a refused
    handshake is closed before `accept` (HTTP 403 on the upgrade request). Clients
    must therefore send the header, e.g. `PREFECT_CLIENT_CUSTOM_HEADERS`.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        is_ws = scope["type"] == "websocket"
        # scope["path"] (not the URL) so a spoofed Host header cannot alter the match.
        app_path = scope["path"].removeprefix(scope.get("root_path", ""))
        route_scopes = resolve_api_scope(app_path, "ws" if is_ws else scope["method"])
        auth = scope.get("auth")
        user_scopes = set(auth.scopes) if auth is not None else set()

        if not route_scopes or "admin" in user_scopes or user_scopes.intersection(route_scopes):
            await self.app(scope, receive, send)
            return

        if is_ws:
            # 1008 = policy violation; closing before accept rejects the upgrade (403).
            await WebSocketClose(code=1008, reason="Forbidden")(scope, receive, send)
            return

        authenticated = "authenticated" in user_scopes
        response = JSONResponse(
            {"exception_message": "Forbidden" if authenticated else "Unauthorized"},
            status_code=403 if authenticated else 401,
            headers=None if authenticated else {"WWW-Authenticate": "Bearer"},
        )
        await response(scope, receive, send)
