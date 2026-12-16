"""Response schemas of the routes wf_prefect adds to the Prefect API."""
from typing import List, Optional

from pydantic import BaseModel, Field


class AclInfo(BaseModel):
    unrestricted: bool = Field(description="The user sees every deployment and run, whatever their ACL tags.")
    tags: List[str] = Field(description='ACL tags of the user, e.g. ["ACL:COMPTA"] (union of their roles).')


class UserInfo(BaseModel):
    """The caller, as resolved from the `Authorization` header."""

    is_authenticated: bool
    identity: Optional[str] = Field(default=None, description="Account id (UUID), or null if not authenticated.")
    display_name: str = ""
    scopes: List[str] = Field(default_factory=list, description="Scopes granted by the user's roles.")
    acl: Optional[AclInfo] = Field(default=None, description="Tag ACL of the user; null when RBAC is disabled.")
