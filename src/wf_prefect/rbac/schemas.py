"""Pydantic schemas for RBAC: accounts, roles, API keys."""
from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from prefect.server.utilities.schemas.bases import ActionBaseModel, ORMBaseModel

from .scopes import Scope


class Role(ORMBaseModel):
    name: str
    scopes: List[Scope] = []


class RoleCreate(ActionBaseModel):
    name: str
    scopes: List[Scope] = []


class RoleUpdate(ActionBaseModel):
    name: Optional[str] = None
    scopes: Optional[List[Scope]] = None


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
