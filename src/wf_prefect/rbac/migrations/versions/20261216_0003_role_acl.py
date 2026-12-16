"""Add the tag ACL to roles: `acl_unrestricted` and `acl_tags`.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16

Upgrade: roles that already exist are marked `acl_unrestricted`, so that enabling the
ACL does not hide anything from current accounts. New roles default to restricted
(they see nothing until given ACL tags or the flag). See docs/acl-design.md.

Downgrade: both columns are dropped (the ACL configuration of roles is lost).
"""
import sqlalchemy as sa
from alembic import op
from prefect.server.utilities.database import JSON

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    # Added with server default true so that existing rows become unrestricted,
    # then switched to false for the roles created from now on.
    with op.batch_alter_table("rbac_role") as batch:
        batch.add_column(
            sa.Column("acl_unrestricted", sa.Boolean(), server_default=sa.true(), nullable=False)
        )
        batch.add_column(sa.Column("acl_tags", JSON(), server_default="[]", nullable=False))
    with op.batch_alter_table("rbac_role") as batch:
        batch.alter_column(
            "acl_unrestricted", existing_type=sa.Boolean(), server_default=sa.false()
        )


def downgrade():
    with op.batch_alter_table("rbac_role") as batch:
        batch.drop_column("acl_tags")
        batch.drop_column("acl_unrestricted")
