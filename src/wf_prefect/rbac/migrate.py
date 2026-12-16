"""Run Alembic commands for the RBAC tables against Prefect's database."""
from pathlib import Path
from typing import Any, Callable, Optional

from alembic import command
from alembic.config import Config
from prefect.server.database import provide_database_interface

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def _config(connection) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.attributes["connection"] = connection
    return cfg


async def _run(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    engine = await provide_database_interface().engine()
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: fn(_config(sync_conn), *args, **kwargs))


async def upgrade(revision: str = "head") -> None:
    await _run(command.upgrade, revision)


async def downgrade(revision: str = "-1") -> None:
    await _run(command.downgrade, revision)


async def current() -> None:
    await _run(command.current, verbose=True)


async def history() -> None:
    await _run(command.history, verbose=False)


async def revision(message: str, autogenerate: bool = True) -> None:
    await _run(command.revision, message=message, autogenerate=autogenerate)
