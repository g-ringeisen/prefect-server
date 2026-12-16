"""Create the RBAC tables (rbac_role, rbac_account, rbac_api_key, rbac_account_role).

Revision ID: 0001
Revises:
Create Date: 2026-12-09

Idempotent: tables that already exist (e.g. created by an earlier `create_all`)
are left untouched.
"""
import sqlalchemy as sa
from alembic import op
from prefect.server.utilities.database import JSON, UUID, Timestamp

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_SQLITE_UUID = """(
    lower(hex(randomblob(4)))
    || '-' || lower(hex(randomblob(2)))
    || '-4' || substr(lower(hex(randomblob(2))),2)
    || '-' || substr('89ab',abs(random()) % 4 + 1, 1) || substr(lower(hex(randomblob(2))),2)
    || '-' || lower(hex(randomblob(6)))
)"""


def _id_default():
    if op.get_bind().dialect.name == "postgresql":
        return sa.text("(GEN_RANDOM_UUID())")
    return sa.text(_SQLITE_UUID)


def _now():
    if op.get_bind().dialect.name == "postgresql":
        return sa.text("now()")
    return sa.text("(strftime('%Y-%m-%d %H:%M:%f000', 'now'))")


def _base_columns():
    return [
        sa.Column("id", UUID(), server_default=_id_default(), nullable=False),
        sa.Column("created", Timestamp(timezone=True), server_default=_now(), nullable=False),
        sa.Column("updated", Timestamp(timezone=True), server_default=_now(), nullable=False),
    ]


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if "rbac_role" not in existing:
        op.create_table(
            "rbac_role",
            *_base_columns(),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("scopes", JSON(), server_default="[]", nullable=False),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_rbac_role")),
            sa.UniqueConstraint("name", name=op.f("uq_rbac_role__name")),
        )
        op.create_index(op.f("ix_rbac_role__updated"), "rbac_role", ["updated"])

    if "rbac_account" not in existing:
        op.create_table(
            "rbac_account",
            *_base_columns(),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("username", sa.String(), nullable=True),
            sa.Column("password", sa.String(), nullable=True),
            sa.Column("email", sa.String(), nullable=True),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_rbac_account")),
        )
        op.create_index(op.f("ix_rbac_account__name"), "rbac_account", ["name"])
        op.create_index(op.f("ix_rbac_account__username"), "rbac_account", ["username"], unique=True)
        op.create_index(op.f("ix_rbac_account__updated"), "rbac_account", ["updated"])

    if "rbac_api_key" not in existing:
        op.create_table(
            "rbac_api_key",
            *_base_columns(),
            sa.Column("key", sa.String(), nullable=False),
            sa.Column("account_id", UUID(), nullable=False),
            sa.ForeignKeyConstraint(
                ["account_id"],
                ["rbac_account.id"],
                name=op.f("fk_rbac_api_key__account_id__rbac_account"),
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_rbac_api_key")),
        )
        op.create_index(op.f("ix_rbac_api_key__key"), "rbac_api_key", ["key"], unique=True)
        op.create_index(op.f("ix_rbac_api_key__updated"), "rbac_api_key", ["updated"])

    if "rbac_account_role" not in existing:
        op.create_table(
            "rbac_account_role",
            sa.Column("account_id", UUID(), nullable=False),
            sa.Column("role_id", UUID(), nullable=False),
            sa.ForeignKeyConstraint(
                ["account_id"],
                ["rbac_account.id"],
                name=op.f("fk_rbac_account_role__account_id__rbac_account"),
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["role_id"],
                ["rbac_role.id"],
                name=op.f("fk_rbac_account_role__role_id__rbac_role"),
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("account_id", "role_id", name=op.f("pk_rbac_account_role")),
        )


def downgrade():
    op.drop_table("rbac_account_role")
    op.drop_table("rbac_api_key")
    op.drop_table("rbac_account")
    op.drop_table("rbac_role")
