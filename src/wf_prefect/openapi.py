"""OpenAPI / Swagger customisation: API prefix, authentication schemes, RBAC and ACL docs."""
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

_ERROR_SCHEMA = {
    "type": "object",
    "properties": {"detail": {"type": "string"}, "exception_message": {"type": "string"}},
}

_RBAC_INFO = """

## Authentication, RBAC and tag ACL (wf_prefect)

- **Authentication** (`Authorization` header): `Basic` (admin or account credentials),
  `Bearer <JWT>`, `Bearer <API key>` / `ApiKey <API key>`. `GET /me` returns the caller.
- **Scopes**: each route lists the scopes it accepts (any one of them, or `admin`).
  401 = not authenticated, 403 = authenticated without the scope.
- **Tag ACL**: a role either sees everything, or only the deployments and flow runs
  carrying one of its ACL tags (`{prefix}...`), and what depends on them (flows, task
  runs, logs, artifacts, states). Lists, counts and pagination only contain visible
  objects; an invisible object answers **404**, as if it did not exist.
"""


def _scopes_note(scopes: list[str]) -> str:
    return "\n\n**Required scope** (any one, or `admin`): " + ", ".join(f"`{getattr(s, 'value', s)}`" for s in scopes)


def customize_openapi(
    app: FastAPI, prefix: str = "", security: bool = False, rbac: bool = False, acl_tag_prefix: str = "ACL:"
) -> None:
    """Wrap `app.openapi`.

    - prefix: prepended to every path, for the schema of an app mounted under a
      path (Prefect's public schema lists paths relative to `/api`, so Swagger's
      "Try it out" would call the wrong URL).
    - security: declare the Basic/Bearer schemes (Swagger "Authorize" button) and
      mark every non-public route (per `api_scopes.py`) as requiring them.
    - rbac: document what the middlewares enforce, which FastAPI cannot see: required
      scopes, 401/403 responses, ACL filtering and the ACL write checks.
    """
    original: Callable[[], dict] = app.openapi

    def openapi() -> dict:
        schema = copy.deepcopy(original())  # the original may cache and share its dict
        if security:
            schema.setdefault("components", {})["securitySchemes"] = SECURITY_SCHEMES
        if rbac:
            info = schema.setdefault("info", {})
            info["description"] = (info.get("description") or "") + _RBAC_INFO.format(prefix=acl_tag_prefix)

        paths = {}
        for path, item in schema.get("paths", {}).items():
            for method, operation in item.items():
                if method not in _HTTP_METHODS:
                    continue
                scopes = resolve_api_scope(path, method)
                if security and scopes:
                    operation["security"] = [{"BasicAuth": []}, {"BearerAuth": []}]
                if rbac and scopes:
                    _document_rbac(operation, path, method, scopes, acl_tag_prefix)
            paths[f"{prefix}{path}"] = item
        schema["paths"] = paths
        return schema

    app.openapi = openapi


def _document_rbac(operation: dict, path: str, method: str, scopes: list[str], acl_tag_prefix: str) -> None:
    from .rbac.acl.criteria import is_filtered_route
    from .rbac.acl.write_guard import AclWriteGuard

    notes = [_scopes_note(scopes)]
    forbidden = "Authenticated without the required scope."
    not_found = None

    clean = path.strip("/")
    segments = clean.split("/")
    guard = AclWriteGuard(app=None, tag_prefix=acl_tag_prefix)  # only its route matchers are used
    if method.upper() == "POST" and clean == "flows":
        notes.append("\n\n**ACL**: not filtered, so that a new flow can be created and read back.")
    elif is_filtered_route(path):
        notes.append(
            "\n\n**ACL**: only objects visible to the caller's ACL tags are read or changed; "
            "an invisible object answers 404."
        )
        not_found = "Not found, or not visible to the caller's ACL tags."
    if guard.handler_for(method.upper(), segments) is not None:
        notes.append(
            f"\n\n**ACL tags** (`{acl_tag_prefix}*`): without the `manage_acl_tags` scope, the caller can only "
            "set their own ACL tags, cannot change the ACL tags of an existing object, and a restricted "
            "caller's new object must carry one of them (an ad-hoc flow run gets the caller's tag when "
            "they have exactly one)."
        )
        forbidden += f" Or: ACL tags (`{acl_tag_prefix}*`) not allowed for the caller."
    if guard.is_reserved(method.upper(), segments, clean):
        notes.append("\n\n**ACL**: reserved to roles that see every ACL tag (unrestricted).")
        forbidden += " Or: reserved to unrestricted roles."

    operation["description"] = (operation.get("description") or "") + "".join(notes)
    responses = operation.setdefault("responses", {})
    content = {"application/json": {"schema": _ERROR_SCHEMA}}
    responses.setdefault("401", {"description": "Not authenticated.", "content": content})
    responses.setdefault("403", {"description": forbidden, "content": content})
    if not_found:
        responses.setdefault("404", {"description": not_found, "content": content})
