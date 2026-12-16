"""Upgrade the Prefect base: install, re-pin requirements.txt, smoke test, roll back on failure."""
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .paths import project_root

# Run in a fresh interpreter: checks the Prefect internals we rely on.
_SMOKE_TEST = """
import wf_prefect.app, wf_prefect.rbac.models, wf_prefect.rbac.router
import prefect.server.api.dependencies as d
assert hasattr(d, 'get_created_by') and hasattr(d, 'get_updated_by')
# Tag ACL (docs/acl-design.md): ORM classes / columns and tag filters it relies on.
from prefect.server.database import orm_models
from prefect.server.schemas.filters import DeploymentFilterTags, FlowRunFilterTags
from wf_prefect.rbac.acl.criteria import REQUIRED_ORM_ATTRIBUTES
for cls, attrs in REQUIRED_ORM_ATTRIBUTES.items():
    for attr in attrs:
        assert hasattr(getattr(orm_models, cls), attr), f'{cls}.{attr} missing'
DeploymentFilterTags(any_=['x']).as_sql_filter(); FlowRunFilterTags(any_=['x']).as_sql_filter()
"""

_PIN = re.compile(r"^prefect==.*$", re.MULTILINE)


def _python(*args: str) -> str:
    return subprocess.run(
        [sys.executable, *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _installed_version() -> str:
    return _python("-c", "import importlib.metadata as m; print(m.version('prefect'))")


def _pip_install(spec: str, *extra: str) -> None:
    subprocess.run([sys.executable, "-m", "pip", "install", *extra, spec], check=True)


def _set_pin(requirements: Path, version: str) -> None:
    requirements.write_text(
        _PIN.sub(f"prefect=={version}", requirements.read_text(encoding="utf-8")),
        encoding="utf-8",
    )


def upgrade_prefect(version: Optional[str] = None) -> None:
    root = project_root()
    if root is None:
        raise SystemExit("upgrade-prefect needs the project sources (requirements.txt not found).")
    requirements = root / "requirements.txt"

    old = _installed_version()
    if version:
        _pip_install(f"prefect=={version}")
    else:
        _pip_install("prefect", "-U")
    new = _installed_version()
    _set_pin(requirements, new)

    env = {**os.environ, "PYTHONPATH": str(root / "src") + os.pathsep + os.environ.get("PYTHONPATH", "")}
    smoke = subprocess.run([sys.executable, "-c", _SMOKE_TEST], env=env, cwd=root)
    if smoke.returncode != 0:
        print(f"Smoke test FAILED on {new}: rolling back to {old}", file=sys.stderr)
        _pip_install(f"prefect=={old}")
        _set_pin(requirements, old)
        raise SystemExit(1)

    print(f"Prefect {old} -> {new} OK.")
    print("Note: migrate_on_start=true, so the DB schema is migrated at next start.")
    print("      Back up the 'prefect' PostgreSQL database first, and restart the server.")
