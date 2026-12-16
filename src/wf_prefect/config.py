"""Authentication / RBAC settings, read from environment variables."""
import os
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class JWTSettings:
    secret_key: str  # shared secret (HS*) or public key (RS*/ES*)
    algorithm: str = "HS256"
    issuer: Optional[str] = None
    audience: Optional[str] = None


@dataclass(frozen=True)
class AuthSettings:
    """
    - JWT_SECRET_KEY / JWT_ALGORITHM / JWT_ISSUER / JWT_AUDIENCE: enable JWT (Bearer) authentication.
    - RBAC_ADMIN_AUTH_STRING ("user:password"): Basic credentials granting the `admin` scope.
    - RBAC_ENABLED (true/false): enforce route scopes and expose /accounts and /roles.
    - RBAC_ACL_TAG_PREFIX (default "ACL:"): tags starting with it are ACL tags.
    """

    jwt: Optional[JWTSettings] = None
    admin_auth_string: Optional[str] = None
    rbac_enabled: bool = False
    acl_tag_prefix: str = "ACL:"

    @property
    def authentication_enabled(self) -> bool:
        return bool(self.jwt or self.admin_auth_string or self.rbac_enabled)

    @classmethod
    def from_env(cls) -> "AuthSettings":
        env = os.environ.get
        jwt = None
        if env("JWT_SECRET_KEY"):
            jwt = JWTSettings(
                secret_key=env("JWT_SECRET_KEY"),
                algorithm=env("JWT_ALGORITHM", "HS256"),
                issuer=env("JWT_ISSUER") or None,
                audience=env("JWT_AUDIENCE") or None,
            )
        return cls(
            jwt=jwt,
            admin_auth_string=env("RBAC_ADMIN_AUTH_STRING") or None,
            rbac_enabled=env("RBAC_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"},
            acl_tag_prefix=env("RBAC_ACL_TAG_PREFIX") or "ACL:",
        )
