"""Command line `wf_prefect` (also `python -m wf_prefect`): start, migrate, upgrade-prefect."""
import asyncio
from typing import Annotated, Optional

import cyclopts

app = cyclopts.App(name="wf_prefect", help="Customised Prefect server.")
migrate_app = cyclopts.App(name="migrate", help="Manage the RBAC tables schema (Alembic).")
app.command(migrate_app)


@app.default
@app.command
def start() -> None:
    """Start the server (default)."""
    from .main import main

    main()


@migrate_app.command
def upgrade(revision: str = "head") -> None:
    """Upgrade to a revision (default: head)."""
    from .rbac import migrate

    asyncio.run(migrate.upgrade(revision))


@migrate_app.command
def downgrade(revision: str = "-1") -> None:
    """Downgrade to a revision (default: -1)."""
    from .rbac import migrate

    asyncio.run(migrate.downgrade(revision))


@migrate_app.command
def current() -> None:
    """Show the current revision."""
    from .rbac import migrate

    asyncio.run(migrate.current())


@migrate_app.command
def history() -> None:
    """Show the revision history."""
    from .rbac import migrate

    asyncio.run(migrate.history())


@migrate_app.command
def revision(
    message: Annotated[str, cyclopts.Parameter(name=["--message", "-m"])],
    *,
    empty: bool = False,
) -> None:
    """Autogenerate a new revision from rbac/models.py (--empty: no autogenerate)."""
    from .rbac import migrate

    asyncio.run(migrate.revision(message, autogenerate=not empty))


@app.command
def upgrade_prefect(version: Optional[str] = None) -> None:
    """Upgrade Prefect (latest, or VERSION), re-pin requirements.txt, smoke test, roll back on failure."""
    from .upgrade import upgrade_prefect as run

    run(version)


def main() -> None:
    from .paths import setup_home

    setup_home()  # before anything imports Prefect settings
    app()
