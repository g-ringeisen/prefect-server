"""Authentication: JWT decoding and the Starlette authentication backend."""
import base64
import binascii
import hmac
import re
from typing import Optional
from uuid import NAMESPACE_OID, UUID, uuid5

import jwt
from pydantic import BaseModel
from starlette.authentication import (
    AuthCredentials,
    AuthenticationBackend,
    AuthenticationError,
    BaseUser,
    HTTPConnection,
    UnauthenticatedUser,
)
from starlette.responses import JSONResponse

from .config import AuthSettings, JWTSettings
from .rbac.acl.context import UNRESTRICTED, AclContext

ADMIN_GUID = UUID("5f622dbe-6ba3-4ce6-87bf-f66cb8326889")
ADMIN_SCOPES = ["admin", "authenticated"]

_JWT_SHAPE = re.compile(r"^eyJ[a-zA-Z0-9-_]+\.[a-zA-Z0-9-_]+\.[a-zA-Z0-9-_]+$")


class User(BaseModel):
    id: UUID
    name: str


class InvalidTokenError(Exception):
    pass


def decode_user(token: str, settings: JWTSettings) -> User:
    """Validate the token (signature, exp, issuer, audience) and build the User.

    Claims: `sub` identifies the user (used as id if it is a UUID, otherwise a
    stable UUID is derived from it); `name` or `preferred_username` is the display
    name, defaulting to `sub`.
    """
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.algorithm],
            issuer=settings.issuer,
            audience=settings.audience,
            options={"require": ["sub"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc

    sub = str(payload["sub"])
    try:
        user_id = UUID(sub)
    except ValueError:
        user_id = uuid5(NAMESPACE_OID, sub)
    name: Optional[str] = payload.get("name") or payload.get("preferred_username")
    return User(id=user_id, name=name or sub)


class AuthUser(BaseUser):
    """`acl`: the tag ACL of the user (RBAC), None when RBAC is disabled."""

    def __init__(self, account_id: UUID, account_name: str, acl: Optional[AclContext] = None) -> None:
        self.account_id = account_id
        self.account_name = account_name
        self.acl = acl

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def display_name(self) -> str:
        return self.account_name

    @property
    def identity(self) -> str:
        return str(self.account_id)


ADMIN_USER = AuthUser(ADMIN_GUID, "Administrator", acl=UNRESTRICTED)


def on_auth_error(conn: HTTPConnection, exc: Exception) -> JSONResponse:
    return JSONResponse(
        {"detail": str(exc)}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
    )


class AuthBackend(AuthenticationBackend):
    """Resolves `Authorization` into a user and scopes.

    Schemes (each one only when configured, otherwise the header is ignored so
    that stock Prefect clients keep working):
      - Basic <user:password>: `RBAC_ADMIN_AUTH_STRING` -> admin; else an account's credentials (RBAC)
      - Bearer <jwt>: JWT_* settings
      - Bearer/ApiKey <key>: an account API key (RBAC)
    A configured scheme with invalid credentials raises (401).
    With RBAC, scopes come from the roles of the account whose id is the user id.
    """

    def __init__(self, settings: AuthSettings) -> None:
        self.settings = settings

    async def authenticate(self, conn: HTTPConnection):
        header = conn.headers.get("Authorization")
        if not header:
            return AuthCredentials([]), UnauthenticatedUser()

        scheme, _, token = header.partition(" ")
        token = token.strip()
        match scheme.lower():
            case "basic":
                result = await self._basic(token)
            case "bearer" if _JWT_SHAPE.match(token):
                result = await self._jwt(token)
            case "bearer" | "apikey":
                result = await self._api_key(token)
            case _:
                result = None

        if result is None:
            return AuthCredentials([]), UnauthenticatedUser()
        user, scopes = result
        return AuthCredentials(scopes), user

    async def _basic(self, token: str):
        admin = self.settings.admin_auth_string
        if not admin and not self.settings.rbac_enabled:
            return None
        try:
            decoded = base64.b64decode(token, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError):
            raise AuthenticationError("Invalid Basic credentials")
        if admin and hmac.compare_digest(decoded.encode(), admin.encode()):
            return ADMIN_USER, list(ADMIN_SCOPES)
        if self.settings.rbac_enabled:
            username, sep, password = decoded.partition(":")
            if sep:
                from .rbac import models

                account = await models.get_account_by_credentials(username, password)
                if account:
                    return await self._for_account(account.id, account.name)
        raise AuthenticationError("Invalid Basic credentials")

    async def _jwt(self, token: str):
        if not self.settings.jwt:
            return None
        try:
            user = decode_user(token, self.settings.jwt)
        except InvalidTokenError as exc:
            raise AuthenticationError(f"Invalid token: {exc}")
        return await self._for_account(user.id, user.name)

    async def _api_key(self, token: str):
        if not self.settings.rbac_enabled:
            return None
        from .rbac import models

        account = await models.get_account_by_api_key(token)
        if account is None:
            raise AuthenticationError("Invalid API key")
        return await self._for_account(account.id, account.name)

    async def _for_account(self, account_id: UUID, name: str):
        scopes = ["authenticated"]
        if not self.settings.rbac_enabled:
            return AuthUser(account_id, name), scopes
        from .rbac import models

        grants = await models.get_account_grants(account_id)
        acl = AclContext(unrestricted=grants.acl_unrestricted, tags=grants.acl_tags)
        return AuthUser(account_id, name, acl), scopes + grants.scopes
