"""Alembic environment for the RBAC tables.

Independent of Prefect's own migration chain: it has its own version table
(`alembic_version_rbac`) and only looks at tables named `rbac_*`.
The connection is provided by `wf_prefect.rbac.migrate` (online mode only).
"""
from alembic import context
from prefect.server.database.orm_models import Base

import wf_prefect.rbac.models  # noqa: F401  (registers the rbac_* tables on Base.metadata)

VERSION_TABLE = "alembic_version_rbac"

config = context.config
connection = config.attributes.get("connection")
if connection is None:
    raise RuntimeError("Run migrations with `python -m wf_prefect migrate ...`.")


def include_object(obj, name, type_, reflected, compare_to):
    table = obj if type_ == "table" else getattr(obj, "table", None)
    table_name = table.name if table is not None else name
    return table_name.startswith("rbac_")


context.configure(
    connection=connection,
    target_metadata=Base.metadata,
    version_table=VERSION_TABLE,
    include_object=include_object,
    render_as_batch=connection.dialect.name == "sqlite",
    compare_type=True,
)

with context.begin_transaction():
    context.run_migrations()
