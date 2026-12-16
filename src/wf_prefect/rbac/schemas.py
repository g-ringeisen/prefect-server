"""Pydantic schemas for RBAC: accounts, roles, API keys."""
from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from prefect.server.utilities.schemas.bases import ActionBaseModel, ORMBaseModel
from pydantic import Field, field_validator

from ..config import AuthSettings
from .scopes import Scope


def _check_acl_tags(tags: Optional[List[str]]) -> Optional[List[str]]:
    """ACL tags must carry the configured prefix (RBAC_ACL_TAG_PREFIX, default "ACL:")."""
    if tags is None:
        return None
    prefix = AuthSettings.from_env().acl_tag_prefix
    invalid = [t for t in tags if not t.startswith(prefix) or t == prefix]
    if invalid:
        raise ValueError(f"ACL tags must start with {prefix!r} and name a group: {invalid}")
    return list(dict.fromkeys(tags))


_ACL_UNRESTRICTED_DOC = "The role sees every deployment and run, whatever their ACL tags."
_ACL_TAGS_DOC = 'ACL tags of the role, e.g. ["ACL:COMPTA"]: it sees the objects carrying one of them.'


class Role(ORMBaseModel):
    name: str
    scopes: List[Scope] = []
    acl_unrestricted: bool = Field(default=False, description=_ACL_UNRESTRICTED_DOC)
    acl_tags: List[str] = Field(default_factory=list, description=_ACL_TAGS_DOC)


class RoleCreate(ActionBaseModel):
    name: str
    scopes: List[Scope] = []
    acl_unrestricted: bool = Field(default=False, description=_ACL_UNRESTRICTED_DOC)
    acl_tags: List[str] = Field(default_factory=list, description=_ACL_TAGS_DOC)

    _acl_tags = field_validator("acl_tags")(_check_acl_tags)


class RoleUpdate(ActionBaseModel):
    name: Optional[str] = None
    scopes: Optional[List[Scope]] = None
    acl_unrestricted: Optional[bool] = Field(default=None, description=_ACL_UNRESTRICTED_DOC)
    acl_tags: Optional[List[str]] = Field(default=None, description=_ACL_TAGS_DOC)

    _acl_tags = field_validator("acl_tags")(_check_acl_tags)


class RoleScopesUpdate(ActionBaseModel):
    """The list is the new authoritative set: any scope not included is revoked."""

    scopes: List[Scope]


class ApiKey(ORMBaseModel):
    """Key metadata: the key itself is never stored nor returned after creation."""

    prefix: str
    account_id: UUID


class ApiKeyCreated(ApiKey):
    """Returned once, by the creation endpoint: `key` cannot be retrieved later."""

    key: str


class Account(ORMBaseModel):
    name: str
    username: Optional[str] = None
    email: Optional[str] = None


class AccountCreate(ActionBaseModel):
    # Optional fixed id: lets an account match the `sub` claim of a JWT.
    id: Optional[UUID] = None
    name: str
    username: Optional[str] = None
    password: Optional[str] = None
    email: Optional[str] = None


class AccountUpdate(ActionBaseModel):
    name: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    email: Optional[str] = None


class AccountWithRoles(Account):
    roles: List[Role] = []
