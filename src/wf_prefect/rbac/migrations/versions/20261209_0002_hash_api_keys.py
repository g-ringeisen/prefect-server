"""Store API keys as SHA-256 hashes instead of clear text.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09

Upgrade: existing keys are hashed in place, so they keep working; their clear
value is no longer stored anywhere (it cannot be read back from the API either).

Downgrade: clear keys cannot be recovered from their hashes, so every API key
is DELETED (they would no longer match anyway). Accounts must create new ones.
"""
import hashlib

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_PREFIX_LENGTH = 8  # same as models.API_KEY_PREFIX_LENGTH (not imported: frozen here)


def upgrade():
    with op.batch_alter_table("rbac_api_key") as batch:
        batch.add_column(sa.Column("key_hash", sa.String(), nullable=True))
        batch.add_column(sa.Column("prefix", sa.String(), nullable=True))

    # Hash in Python (identical on PostgreSQL and SQLite, same function as the app).
    bind = op.get_bind()
    table = sa.table(
        "rbac_api_key",
        sa.column("id"),
        sa.column("key", sa.String()),
        sa.column("key_hash", sa.String()),
        sa.column("prefix", sa.String()),
    )
    for row_id, key in bind.execute(sa.select(table.c.id, table.c.key)).all():
        bind.execute(
            table.update()
            .where(table.c.id == row_id)
            .values(
                key_hash=hashlib.sha256(key.encode()).hexdigest(),
                prefix=key[:_PREFIX_LENGTH],
            )
        )

    with op.batch_alter_table("rbac_api_key") as batch:
        batch.alter_column("key_hash", existing_type=sa.String(), nullable=False)
        batch.alter_column("prefix", existing_type=sa.String(), nullable=False)
        batch.drop_index("ix_rbac_api_key__key")
        batch.drop_column("key")
        batch.create_index("ix_rbac_api_key__key_hash", ["key_hash"], unique=True)


def downgrade():
    # Clear keys are gone: revoke them all rather than restore an unusable column.
    op.execute("DELETE FROM rbac_api_key")
    with op.batch_alter_table("rbac_api_key") as batch:
        batch.drop_index("ix_rbac_api_key__key_hash")
        batch.add_column(sa.Column("key", sa.String(), nullable=False))
        batch.create_index("ix_rbac_api_key__key", ["key"], unique=True)
        batch.drop_column("prefix")
        batch.drop_column("key_hash")
