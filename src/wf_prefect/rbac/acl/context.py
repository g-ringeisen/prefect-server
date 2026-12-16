"""The ACL of the current request, shared with the SQL criteria through a ContextVar."""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class AclContext:
    """`unrestricted`: sees everything. Otherwise only the objects carrying one of `tags`."""

    unrestricted: bool
    tags: frozenset[str] = frozenset()

    def as_dict(self) -> dict:
        return {"unrestricted": self.unrestricted, "tags": sorted(self.tags)}


UNRESTRICTED = AclContext(unrestricted=True)
# Authenticated without any grant, or not authenticated at all: sees nothing.
NOTHING = AclContext(unrestricted=False)

# None = no request context (Prefect background services) -> no filtering.
_current_acl: ContextVar[Optional[AclContext]] = ContextVar("wf_prefect_acl", default=None)


def current_acl() -> Optional[AclContext]:
    return _current_acl.get()


def restricted_acl() -> Optional[AclContext]:
    """The current ACL if it restricts anything, else None."""
    acl = _current_acl.get()
    return None if acl is None or acl.unrestricted else acl


def set_acl(acl: Optional[AclContext]):
    """Returns the token to pass to `reset_acl`."""
    return _current_acl.set(acl)


def reset_acl(token) -> None:
    _current_acl.reset(token)
