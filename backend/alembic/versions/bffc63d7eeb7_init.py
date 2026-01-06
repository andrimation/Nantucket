"""init

Revision ID: bffc63d7eeb7
Revises: 2f95aa5ecdda
Create Date: 2025-12-02 12:12:44.428338
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "bffc63d7eeb7"
down_revision: Union[str, Sequence[str], None] = "2f95aa5ecdda"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    if "users" not in inspector.get_table_names():
        return

    columns = {c["name"] for c in inspector.get_columns("users")}
    indexes = {i["name"] for i in inspector.get_indexes("users")}

    # ---- ADD COLUMN ----
    if "subscription_type" not in columns:
        op.add_column(
            "users",
            sa.Column("subscription_type", sa.String(), nullable=True),
        )

    # ---- CREATE INDEX ----
    index_name = op.f("ix_users_subscription_type")
    if index_name not in indexes:
        op.create_index(
            index_name,
            "users",
            ["subscription_type"],
            unique=True,
        )


def downgrade() -> None:
    # downgrade celowo pusty (forward-only)
    pass
