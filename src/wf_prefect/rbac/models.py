"""RBAC persistence: ORM models (on Prefect's declarative Base) and store functions.

The tables are not part of Prefect's own Alembic chain: their schema is managed by
`rbac/migrations` (`python -m wf_prefect migrate ...`).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from typing import List, Optional, Sequence
from uuid import UUID

import sqlalchemy as sa
from prefect.server.database import PrefectDBInterface, db_injector
from prefect.server.database.orm_models import Base
from prefect.server.utilities.database import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import schemas
from .scopes import Scope

# --------------------------------------------------------------------------- #
# Tables
# --------------------------------------------------------------------------- #

rbac_account_role = sa.Table(
    "rbac_account_role",
    Base.registry.metadata,
    sa.Column(
        "account_id",
        sa.ForeignKey("rbac_account.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    ),
    sa.Column(
        "role_id",
        sa.ForeignKey("rbac_role.id", ondelete="CASCADE"),
        primary_key=True,
        nullable=False,
    ),
)


class RoleModel(Base):
    __tablename__ = "rbac_role"

    name: Mapped[str] = mapped_column(sa.String, nullable=False)
    # JSON list of scope values, e.g. ["see_flows", "run_flows"].
    scopes: Mapped[List[str]] = mapped_column(
        JSON, server_default="[]", default=list, nullable=False
    )
    # Tag ACL: a role either sees everything, or only the objects carrying one of
    # its ACL tags (full tags, e.g. ["ACL:COMPTA"]). See docs/acl-design.md.
    acl_unrestricted: Mapped[bool] = mapped_column(
        sa.Boolean, server_default=sa.false(), default=False, nullable=False
    )
    acl_tags: Mapped[List[str]] = mapped_column(
        JSON, server_default="[]", default=list, nullable=False
    )
    accounts: Mapped[List["AccountModel"]] = relationship(
        secondary=rbac_account_role,
        back_populates="roles",
        lazy="raise",
        passive_deletes=True,
    )

    __table_args__ = (sa.UniqueConstraint("name", name="uq_rbac_role__name"),)


class ApiKeyModel(Base):
    """An account API key. Only its SHA-256 is stored: the key itself is shown once, at creation."""

    __tablename__ = "rbac_api_key"

    key_hash: Mapped[str] = mapped_column(sa.String, nullable=False)
    # First characters of the key, to let users tell their keys apart (not a secret).
    prefix: Mapped[str] = mapped_column(sa.String, nullable=False)
    account_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("rbac_account.id", ondelete="CASCADE"), nullable=False
    )

    __table_args__ = (sa.Index("ix_rbac_api_key__key_hash", "key_hash", unique=True),)


class AccountModel(Base):
    __tablename__ = "rbac_account"

    name: Mapped[str] = mapped_column(sa.String, nullable=False)
    username: Mapped[Optional[str]] = mapped_column(sa.String, nullable=True)
    password: Mapped[Optional[str]] = mapped_column(sa.String, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(sa.String, nullable=True)

    roles: Mapped[List[RoleModel]] = relationship(
        secondary=rbac_account_role,
        back_populates="accounts",
        lazy="selectin",
        passive_deletes=True,
    )

    __table_args__ = (
        sa.Index("ix_rbac_account__name", "name"),
        sa.Index("ix_rbac_account__username", "username", unique=True),
    )


# --------------------------------------------------------------------------- #
# Password hashing (salted PBKDF2, stdlib only)
# --------------------------------------------------------------------------- #

_PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), _PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: Optional[str]) -> bool:
    if not stored:
        return False
    try:
        algo, iterations, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt.encode(), int(iterations)
        ).hex()
    except ValueError:
        return False
    return hmac.compare_digest(candidate, digest)


# --------------------------------------------------------------------------- #
# API key hashing: a plain SHA-256 is enough for 256-bit random keys (no salt or
# stretching needed, unlike passwords), and keeps the lookup a single indexed query.
# --------------------------------------------------------------------------- #

API_KEY_PREFIX_LENGTH = 8


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


# --------------------------------------------------------------------------- #
# Roles
# --------------------------------------------------------------------------- #


@db_injector
async def list_roles(db: PrefectDBInterface) -> Sequence[schemas.Role]:
    async with db.session_context(begin_transaction=True) as session:
        result = await session.execute(sa.select(RoleModel))
        return [schemas.Role.model_validate(r) for r in result.scalars().all()]


@db_injector
async def create_role(db: PrefectDBInterface, payload: schemas.RoleCreate) -> schemas.Role:
    role = RoleModel(
        name=payload.name,
        scopes=[s.value for s in payload.scopes],
        acl_unrestricted=payload.acl_unrestricted,
        acl_tags=list(payload.acl_tags),
    )
    async with db.session_context(begin_transaction=True) as session:
        session.add(role)
        await session.flush()
        await session.refresh(role)
        return schemas.Role.model_validate(role)


@db_injector
async def get_role(db: PrefectDBInterface, role_id: UUID) -> Optional[schemas.Role]:
    async with db.session_context(begin_transaction=True) as session:
        role = await session.get(RoleModel, role_id)
        return schemas.Role.model_validate(role) if role else None


@db_injector
async def update_role(
    db: PrefectDBInterface, role_id: UUID, payload: schemas.RoleUpdate
) -> Optional[schemas.Role]:
    async with db.session_context(begin_transaction=True) as session:
        role = await session.get(RoleModel, role_id)
        if role is None:
            return None
        if payload.name is not None:
            role.name = payload.name
        if payload.scopes is not None:
            role.scopes = [s.value for s in payload.scopes]
        if payload.acl_unrestricted is not None:
            role.acl_unrestricted = payload.acl_unrestricted
        if payload.acl_tags is not None:
            role.acl_tags = list(payload.acl_tags)
        await session.flush()
        await session.refresh(role)
        return schemas.Role.model_validate(role)


@db_injector
async def delete_role(db: PrefectDBInterface, role_id: UUID) -> bool:
    async with db.session_context(begin_transaction=True) as session:
        role = await session.get(RoleModel, role_id)
        if role is None:
            return False
        await session.delete(role)
        await session.flush()
        return True


@db_injector
async def update_role_scopes(
    db: PrefectDBInterface, role_id: UUID, scopes: List[Scope]
) -> Optional[schemas.Role]:
    async with db.session_context(begin_transaction=True) as session:
        role = await session.get(RoleModel, role_id)
        if role is None:
            return None
        role.scopes = [s.value for s in scopes]
        await session.flush()
        await session.refresh(role)
        return schemas.Role.model_validate(role)


# --------------------------------------------------------------------------- #
# Accounts
# --------------------------------------------------------------------------- #


@db_injector
async def list_accounts(db: PrefectDBInterface) -> List[schemas.Account]:
    async with db.session_context(begin_transaction=True) as session:
        result = await session.execute(sa.select(AccountModel))
        return [schemas.Account.model_validate(a) for a in result.scalars().all()]


@db_injector
async def create_account(
    db: PrefectDBInterface, payload: schemas.AccountCreate
) -> schemas.Account:
    values = {}
    if payload.id is not None:
        values["id"] = payload.id
    account = AccountModel(
        name=payload.name,
        username=payload.username,
        password=hash_password(payload.password) if payload.password else None,
        email=payload.email,
        **values,
    )
    async with db.session_context(begin_transaction=True) as session:
        session.add(account)
        await session.flush()
        await session.refresh(account)
        return schemas.Account.model_validate(account)


@db_injector
async def get_account(db: PrefectDBInterface, account_id: UUID) -> Optional[schemas.Account]:
    async with db.session_context(begin_transaction=True) as session:
        account = await session.get(AccountModel, account_id)
        return schemas.Account.model_validate(account) if account else None


@db_injector
async def update_account(
    db: PrefectDBInterface, account_id: UUID, payload: schemas.AccountUpdate
) -> Optional[schemas.Account]:
    async with db.session_context(begin_transaction=True) as session:
        account = await session.get(AccountModel, account_id)
        if account is None:
            return None
        if payload.name is not None:
            account.name = payload.name
        if payload.username is not None:
            account.username = payload.username
        if payload.password is not None:
            account.password = hash_password(payload.password)
        if payload.email is not None:
            account.email = payload.email
        await session.flush()
        await session.refresh(account)
        return schemas.Account.model_validate(account)


@db_injector
async def delete_account(db: PrefectDBInterface, account_id: UUID) -> bool:
    async with db.session_context(begin_transaction=True) as session:
        account = await session.get(AccountModel, account_id)
        if account is None:
            return False
        await session.delete(account)
        await session.flush()
        return True


@db_injector
async def get_account_with_roles(
    db: PrefectDBInterface, account_id: UUID
) -> Optional[schemas.AccountWithRoles]:
    async with db.session_context(begin_transaction=True) as session:
        account = await session.get(AccountModel, account_id)
        return schemas.AccountWithRoles.model_validate(account) if account else None


@db_injector
async def assign_role(db: PrefectDBInterface, account_id: UUID, role_id: UUID) -> bool:
    async with db.session_context(begin_transaction=True) as session:
        account = await session.get(AccountModel, account_id)
        role = await session.get(RoleModel, role_id)
        if account is None or role is None:
            return False
        if role not in account.roles:
            account.roles.append(role)
            await session.flush()
        return True


@db_injector
async def remove_role(db: PrefectDBInterface, account_id: UUID, role_id: UUID) -> bool:
    async with db.session_context(begin_transaction=True) as session:
        account = await session.get(AccountModel, account_id)
        role = await session.get(RoleModel, role_id)
        if account is None or role is None or role not in account.roles:
            return False
        account.roles.remove(role)
        await session.flush()
        return True


# --------------------------------------------------------------------------- #
# API keys
# --------------------------------------------------------------------------- #


@db_injector
async def create_api_key(
    db: PrefectDBInterface, account_id: UUID
) -> Optional[schemas.ApiKeyCreated]:
    """Create a key; the returned object is the only place the clear key ever appears."""
    async with db.session_context(begin_transaction=True) as session:
        if await session.get(AccountModel, account_id) is None:
            return None
        key = secrets.token_urlsafe(32)
        api_key = ApiKeyModel(
            key_hash=hash_api_key(key),
            prefix=key[:API_KEY_PREFIX_LENGTH],
            account_id=account_id,
        )
        session.add(api_key)
        await session.flush()
        await session.refresh(api_key)
        return schemas.ApiKeyCreated(
            **schemas.ApiKey.model_validate(api_key).model_dump(), key=key
        )


@db_injector
async def list_api_keys(
    db: PrefectDBInterface, account_id: UUID
) -> Optional[List[schemas.ApiKey]]:
    async with db.session_context(begin_transaction=True) as session:
        if await session.get(AccountModel, account_id) is None:
            return None
        result = await session.execute(
            sa.select(ApiKeyModel).where(ApiKeyModel.account_id == account_id)
        )
        return [schemas.ApiKey.model_validate(k) for k in result.scalars().all()]


@db_injector
async def get_api_key(db: PrefectDBInterface, key_id: UUID) -> Optional[schemas.ApiKey]:
    async with db.session_context(begin_transaction=True) as session:
        api_key = await session.get(ApiKeyModel, key_id)
        return schemas.ApiKey.model_validate(api_key) if api_key else None


@db_injector
async def delete_api_key(db: PrefectDBInterface, account_id: UUID, key_id: UUID) -> bool:
    async with db.session_context(begin_transaction=True) as session:
        result = await session.execute(
            sa.delete(ApiKeyModel).where(
                ApiKeyModel.id == key_id, ApiKeyModel.account_id == account_id
            )
        )
        return result.rowcount > 0


# --------------------------------------------------------------------------- #
# Lookups used by the authentication backend
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class AccountGrants:
    """What the roles of an account grant, consolidated."""

    scopes: List[str]
    acl_unrestricted: bool
    acl_tags: frozenset[str]


@db_injector
async def get_account_grants(db: PrefectDBInterface, account_id: UUID) -> AccountGrants:
    """De-duplicated scopes and ACL of all roles of the account.

    ACL: union of the roles' tags; one role with `acl_unrestricted` is enough.
    An unknown account gets nothing (no scope, restricted, no tag).
    """
    async with db.session_context(begin_transaction=True) as session:
        account = await session.get(AccountModel, account_id)
        roles = account.roles if account is not None else []
        scopes: dict[str, None] = {}
        for role in roles:
            for scope in role.scopes:
                scopes[scope] = None
        return AccountGrants(
            scopes=list(scopes),
            acl_unrestricted=any(role.acl_unrestricted for role in roles),
            acl_tags=frozenset(tag for role in roles for tag in role.acl_tags),
        )


@db_injector
async def get_account_by_api_key(
    db: PrefectDBInterface, key: str
) -> Optional[schemas.Account]:
    async with db.session_context(begin_transaction=True) as session:
        result = await session.execute(
            sa.select(AccountModel)
            .join(ApiKeyModel, ApiKeyModel.account_id == AccountModel.id)
            .where(ApiKeyModel.key_hash == hash_api_key(key))
        )
        account = result.scalars().first()
        return schemas.Account.model_validate(account) if account else None


@db_injector
async def get_account_by_credentials(
    db: PrefectDBInterface, username: str, password: str
) -> Optional[schemas.Account]:
    async with db.session_context(begin_transaction=True) as session:
        result = await session.execute(
            sa.select(AccountModel).where(AccountModel.username == username)
        )
        account = result.scalars().first()
        if account is None or not verify_password(password, account.password):
            return None
        return schemas.Account.model_validate(account)
