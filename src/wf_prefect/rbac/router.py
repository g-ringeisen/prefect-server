"""RBAC routers: /accounts and /roles."""
from __future__ import annotations

from typing import List
from uuid import UUID

from fastapi import HTTPException, Path, status
from prefect.server.utilities.server import PrefectRouter

from . import models
from . import schemas as schema

accounts_router = PrefectRouter(prefix="/accounts", tags=["Accounts"])
roles_router = PrefectRouter(prefix="/roles", tags=["Roles"])


def _not_found(what: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found.")


# ------------------------------- accounts ---------------------------------- #


@accounts_router.get("/")
async def list_accounts() -> List[schema.Account]:
    return await models.list_accounts()


@accounts_router.post("/", status_code=status.HTTP_201_CREATED)
async def create_account(payload: schema.AccountCreate) -> schema.Account:
    return await models.create_account(payload)


@accounts_router.get("/{account_id}")
async def get_account(account_id: UUID = Path(..., description="The account ID.")) -> schema.Account:
    account = await models.get_account(account_id)
    if not account:
        raise _not_found("Account")
    return account


@accounts_router.patch("/{account_id}")
async def update_account(
    payload: schema.AccountUpdate,
    account_id: UUID = Path(..., description="The account ID."),
) -> schema.Account:
    account = await models.update_account(account_id, payload)
    if not account:
        raise _not_found("Account")
    return account


@accounts_router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(account_id: UUID = Path(..., description="The account ID.")) -> None:
    if not await models.delete_account(account_id):
        raise _not_found("Account")


@accounts_router.get("/{account_id}/roles")
async def get_account_roles(
    account_id: UUID = Path(..., description="The account ID."),
) -> schema.AccountWithRoles:
    account = await models.get_account_with_roles(account_id)
    if not account:
        raise _not_found("Account")
    return account


@accounts_router.post("/{account_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def assign_role_to_account(
    account_id: UUID = Path(..., description="The account ID."),
    role_id: UUID = Path(..., description="The role ID to assign."),
) -> None:
    if not await models.assign_role(account_id, role_id):
        raise _not_found("Account or role")


@accounts_router.delete("/{account_id}/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_role_from_account(
    account_id: UUID = Path(..., description="The account ID."),
    role_id: UUID = Path(..., description="The role ID to remove."),
) -> None:
    if not await models.remove_role(account_id, role_id):
        raise _not_found("Account or role assignment")


@accounts_router.post("/{account_id}/api_keys/", status_code=status.HTTP_201_CREATED)
async def create_api_key(
    account_id: UUID = Path(..., description="The account ID."),
) -> schema.ApiKeyCreated:
    """Create an API key. The key is in this response only: store it, it cannot be read again."""
    api_key = await models.create_api_key(account_id=account_id)
    if not api_key:
        raise _not_found("Account")
    return api_key


@accounts_router.get("/{account_id}/api_keys/")
async def list_api_keys(
    account_id: UUID = Path(..., description="The account ID."),
) -> List[schema.ApiKey]:
    api_keys = await models.list_api_keys(account_id=account_id)
    if api_keys is None:
        raise _not_found("Account")
    return api_keys


@accounts_router.get("/{account_id}/api_keys/{api_key_id}")
async def get_api_key(
    account_id: UUID = Path(..., description="The account ID."),
    api_key_id: UUID = Path(..., description="The api key ID."),
) -> schema.ApiKey:
    api_key = await models.get_api_key(key_id=api_key_id)
    if not api_key or api_key.account_id != account_id:
        raise _not_found("Api Key")
    return api_key


@accounts_router.delete("/{account_id}/api_keys/{api_key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(
    account_id: UUID = Path(..., description="The account ID."),
    api_key_id: UUID = Path(..., description="The api key ID."),
) -> None:
    if not await models.delete_api_key(account_id=account_id, key_id=api_key_id):
        raise _not_found("Api Key")


# --------------------------------- roles ----------------------------------- #


@roles_router.get("/")
async def list_roles() -> List[schema.Role]:
    return await models.list_roles()


@roles_router.post("/", status_code=status.HTTP_201_CREATED)
async def create_role(payload: schema.RoleCreate) -> schema.Role:
    return await models.create_role(payload)


@roles_router.get("/{role_id}")
async def get_role(role_id: UUID = Path(..., description="The role ID.")) -> schema.Role:
    role = await models.get_role(role_id)
    if not role:
        raise _not_found("Role")
    return role


@roles_router.patch("/{role_id}")
async def update_role(
    payload: schema.RoleUpdate,
    role_id: UUID = Path(..., description="The role ID."),
) -> schema.Role:
    role = await models.update_role(role_id, payload)
    if not role:
        raise _not_found("Role")
    return role


@roles_router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(role_id: UUID = Path(..., description="The role ID.")) -> None:
    if not await models.delete_role(role_id):
        raise _not_found("Role")


@roles_router.post("/{role_id}/scopes")
async def update_role_scopes(
    payload: schema.RoleScopesUpdate,
    role_id: UUID = Path(..., description="The role ID."),
) -> schema.Role:
    """Replace the full list of scopes of a role."""
    role = await models.update_role_scopes(role_id, payload.scopes)
    if not role:
        raise _not_found("Role")
    return role
