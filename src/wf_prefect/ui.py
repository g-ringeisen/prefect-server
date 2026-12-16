"""Serve the wf_prefect UI (React build in `ui/dist`) at "/", next to Prefect's ui-v2 at "/v2".

Our UI replaces Prefect's at "/": static files with a single-page-app fallback to
`index.html`. Requests under "/v2" still go to Prefect's own UI app (ui-v2, meant for
administrators: it validates logins on `/api/admin/version`, an `admin` route).
`GET /ui-settings` is shared by both UIs and keeps Prefect's response shape.
Without a build, Prefect's UI is kept as is.
"""
import logging
import mimetypes
import os
from pathlib import Path
from typing import Optional

import prefect.settings
from fastapi import FastAPI
from prefect.server.schemas.ui import UISettings
from pydantic import Field
from starlette.exceptions import HTTPException
from starlette.responses import RedirectResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from .paths import project_root

logger = logging.getLogger(__name__)

PREFECT_UI_PREFIX = "/v2"


class WfUISettings(UISettings):
    """Prefect's UI settings plus what only the wf_prefect UI reads."""

    acl_tag_prefix: str = Field(description='Prefix of the ACL tags (e.g. "ACL:"), shown apart by the UI.')


class SpaStaticFiles(StaticFiles):
    """Static files; unknown paths serve `index.html` (client-side routes)."""

    async def get_response(self, path: str, scope: Scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)


class UiDispatcher:
    """Send "/v2" and "/v2/..." to Prefect's UI app, everything else to ours."""

    def __init__(self, ours: ASGIApp, prefect_ui: ASGIApp) -> None:
        self.ours = ours
        self.prefect_ui = prefect_ui

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if path == PREFECT_UI_PREFIX and scope["type"] == "http":
            # Prefect's static mount only matches "/v2/...".
            await RedirectResponse(f"{PREFECT_UI_PREFIX}/", status_code=307)(scope, receive, send)
        elif path.startswith(f"{PREFECT_UI_PREFIX}/"):
            await self.prefect_ui(scope, receive, send)
        else:
            await self.ours(scope, receive, send)


def ui_directory() -> Optional[Path]:
    """`WF_UI_DIRECTORY` if set, else `<project>/ui/dist`; None without a build."""
    configured = os.environ.get("WF_UI_DIRECTORY")
    root = project_root()
    directory = Path(configured) if configured else (root / "ui" / "dist" if root else None)
    return directory if directory and (directory / "index.html").is_file() else None


def create_ui_app(
    directory: Path, auth_enabled: bool, acl_tag_prefix: str, prefect_ui_available: bool
) -> FastAPI:
    if os.name == "nt":
        # Windows may map .js to text/plain, which browsers refuse for modules.
        mimetypes.add_type("application/javascript", ".js")
    ui_app = FastAPI(title="wf_prefect UI", docs_url=None, redoc_url=None, openapi_url=None)

    @ui_app.get("/ui-settings")
    def ui_settings() -> WfUISettings:  # type: ignore[reportUnusedFunction]
        # Prefect's shape, read by ui-v2 too. "BASIC" makes ui-v2 show its login form
        # (user:password typed in the password field); our UI only checks it is set.
        return WfUISettings(
            api_url=prefect.settings.PREFECT_UI_API_URL.value(),
            csrf_enabled=prefect.settings.PREFECT_SERVER_CSRF_PROTECTION_ENABLED.value(),
            auth="BASIC" if auth_enabled else None,
            flags=[],
            default_ui="v2",
            available_uis=["v2"] if prefect_ui_available else [],
            v1_base_url=None,
            v2_base_url=PREFECT_UI_PREFIX if prefect_ui_available else None,
            acl_tag_prefix=acl_tag_prefix,
        )

    ui_app.mount("/", SpaStaticFiles(directory=directory, html=True), name="static")
    return ui_app


def mount_ui(app: FastAPI, auth_enabled: bool, acl_tag_prefix: str) -> None:
    """Put our UI at "/" in Prefect's UI mount ("/", name "ui"), keeping ui-v2 at "/v2"."""
    if not prefect.settings.PREFECT_UI_ENABLED.value():
        return
    directory = ui_directory()
    if directory is None:
        logger.info("No wf_prefect UI build (ui/dist or WF_UI_DIRECTORY): serving Prefect's UI.")
        return
    if _normalized_serve_base() != "/":
        logger.warning(
            "PREFECT_UI_SERVE_BASE is not '/': the wf_prefect UI is not served (unsupported)."
        )
        return
    routes = app.router.routes
    for index, route in enumerate(routes):
        if isinstance(route, Mount) and route.name == "ui":
            prefect_ui = route.app
            prefect_ui_available = prefect.__ui_v2_static_path__ is not None and os.path.isdir(
                str(prefect.__ui_v2_static_path__)
            )
            ours = create_ui_app(directory, auth_enabled, acl_tag_prefix, prefect_ui_available)
            routes[index] = Mount("/", app=UiDispatcher(ours, prefect_ui), name="ui")
            logger.info(
                "Serving the wf_prefect UI from %s%s",
                directory,
                f", Prefect's UI at {PREFECT_UI_PREFIX}" if prefect_ui_available else "",
            )
            return
    logger.warning("Prefect's UI mount not found: the wf_prefect UI is not served.")


def _normalized_serve_base() -> str:
    base = prefect.settings.PREFECT_UI_SERVE_BASE.value() or "/"
    return base.rstrip("/") or "/"
