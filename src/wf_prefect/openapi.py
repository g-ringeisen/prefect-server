"""OpenAPI / Swagger customisation: API prefix and authentication schemes."""
import copy
from typing import Callable

from fastapi import FastAPI

from .rbac.api_scopes import resolve_api_scope

_HTTP_METHODS = {"get", "put", "post", "delete", "patch"}

SECURITY_SCHEMES = {
    "BasicAuth": {"type": "http", "scheme": "basic"},
    # JWT, or an account API key (both are accepted as Bearer tokens).
    "BearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
}


def customize_openapi(app: FastAPI, prefix: str = "", security: bool = False) -> None:
    """Wrap `app.openapi`.

    - prefix: prepended to every path, for the schema of an app mounted under a
      path (Prefect's public schema lists paths relative to `/api`, so Swagger's
      "Try it out" would call the wrong URL).
    - security: declare the Basic/Bearer schemes (Swagger "Authorize" button) and
      mark every non-public route (per `api_scopes.py`) as requiring them.
    """
    original: Callable[[], dict] = app.openapi

    def openapi() -> dict:
        schema = copy.deepcopy(original())  # the original may cache and share its dict
        if security:
            schema.setdefault("components", {})["securitySchemes"] = SECURITY_SCHEMES

        paths = {}
        for path, item in schema.get("paths", {}).items():
            if security:
                for method, operation in item.items():
                    if method in _HTTP_METHODS and resolve_api_scope(path, method):
                        operation["security"] = [{"BasicAuth": []}, {"BearerAuth": []}]
            paths[f"{prefix}{path}"] = item
        schema["paths"] = paths
        return schema

    app.openapi = openapi
