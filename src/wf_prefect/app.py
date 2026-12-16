"""Application factory: the Prefect server app with our overrides applied."""
import logging
import os
from contextlib import asynccontextmanager

import prefect.server.api.dependencies as prefect_dependencies
from fastapi import Request
from prefect.server.api.server import create_app
from prefect.settings import PREFECT_SERVER_API_BASE_PATH, PREFECT_SERVER_DATABASE_MIGRATE_ON_START
from starlette.middleware.authentication import AuthenticationMiddleware

from .auth import AuthBackend, on_auth_error
from .config import AuthSettings
from .dependencies import custom_get_created_by, custom_get_updated_by
from .openapi import customize_openapi
from .schemas import AclInfo, UserInfo
from .ui import mount_ui

logger = logging.getLogger(__name__)


def create_custom_app():
    settings = AuthSettings.from_env()
    app = create_app(final=True, webserver_only=False)
    api_app = app.api_app
    api_app.dependency_overrides[prefect_dependencies.get_created_by] = custom_get_created_by
    api_app.dependency_overrides[prefect_dependencies.get_updated_by] = custom_get_updated_by
    # Most routes depend on the async variants. Prefect currently maps them to the
    # overrides above through a private table: register them explicitly as well.
    for name, override in (("aget_created_by", custom_get_created_by), ("aget_updated_by", custom_get_updated_by)):
        if hasattr(prefect_dependencies, name):
            api_app.dependency_overrides[getattr(prefect_dependencies, name)] = override

    if os.environ.get("PREFECT_SERVER_API_AUTH_STRING"):
        logger.warning(
            "PREFECT_SERVER_API_AUTH_STRING is set: Prefect's own Basic-auth check rejects "
            "JWT/API-key requests. Use RBAC_ADMIN_AUTH_STRING instead."
        )

    @api_app.get("/me", tags=["Root"])
    async def user_information(request: Request) -> UserInfo:  # type: ignore[reportUnusedFunction]
        """The caller: identity, scopes and tag ACL (to adapt a UI to the user's rights)."""
        user = request.scope.get("user")
        if not (user and user.is_authenticated):
            return UserInfo(is_authenticated=False)
        acl = getattr(user, "acl", None)
        return UserInfo(
            is_authenticated=True,
            identity=user.identity,
            display_name=user.display_name,
            scopes=list(request.scope["auth"].scopes),
            acl=AclInfo(**acl.as_dict()) if acl else None,
        )

    # The last middleware added is the outermost: authentication must run first.
    if settings.rbac_enabled:
        from .rbac import migrate as rbac_migrate
        from .rbac.acl.criteria import install_acl_criteria
        from .rbac.acl.middleware import AclContextMiddleware
        from .rbac.acl.write_guard import AclWriteGuard
        from .rbac.middleware import AuthorizationMiddleware
        from .rbac.router import accounts_router, roles_router

        if not settings.admin_auth_string:
            logger.warning("RBAC_ENABLED without RBAC_ADMIN_AUTH_STRING: no admin can bootstrap accounts.")
        api_app.include_router(accounts_router)
        api_app.include_router(roles_router)
        # Tag ACL (docs/acl-design.md). Order, outermost first: authentication ->
        # route scopes -> ACL context -> write-time ACL checks -> Prefect.
        install_acl_criteria()
        api_app.add_middleware(AclWriteGuard, tag_prefix=settings.acl_tag_prefix)
        api_app.add_middleware(AclContextMiddleware)
        api_app.add_middleware(AuthorizationMiddleware)

        original_lifespan = app.router.lifespan_context

        @asynccontextmanager
        async def lifespan(a):
            async with original_lifespan(a) as state:
                # Same switch as Prefect's own migrations, applied after them.
                if PREFECT_SERVER_DATABASE_MIGRATE_ON_START.value():
                    await rbac_migrate.upgrade()
                yield state

        app.router.lifespan_context = lifespan

    if settings.authentication_enabled:
        api_app.add_middleware(AuthenticationMiddleware, backend=AuthBackend(settings), on_error=on_auth_error)
    else:
        logger.warning("No JWT_SECRET_KEY / RBAC_ADMIN_AUTH_STRING / RBAC_ENABLED: authentication disabled.")

    # Swagger: /docs (public app, paths prefixed with the API mount path) and /api/docs.
    security = settings.authentication_enabled
    docs = dict(security=security, rbac=settings.rbac_enabled, acl_tag_prefix=settings.acl_tag_prefix)
    customize_openapi(app, prefix=PREFECT_SERVER_API_BASE_PATH.value() or "/api", **docs)
    customize_openapi(api_app, **docs)

    # Our React UI (ui/dist) replaces Prefect's at "/" when it has been built.
    mount_ui(app, auth_enabled=settings.authentication_enabled, acl_tag_prefix=settings.acl_tag_prefix)
    return app
