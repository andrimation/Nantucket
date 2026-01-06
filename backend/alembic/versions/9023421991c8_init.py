"""init

Revision ID: 9023421991c8
Revises: b595edf387b7
Create Date: 2025-12-02 19:18:34.173781
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "9023421991c8"
down_revision: Union[str, Sequence[str], None] = "b595edf387b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    if "users" not in inspector.get_table_names():
        return

    columns = {c["name"] for c in inspector.get_columns("users")}
    indexes = {i["name"] for i in inspector.get_indexes("users")}

    # ---- ADD subscription_id ----
    if "subscription_id" not in columns:
        op.add_column(
            "users",
            sa.Column("subscription_id", sa.String(), nullable=True),
        )

    # ---- DROP OLD BROKEN INDEX ----
    old_index = op.f("ix_users_subscription_idsubscription_id")
    if old_index in indexes:
        op.drop_index(old_index, table_name="users")

    # ---- CREATE CORRECT INDEX ----
    new_index = op.f("ix_users_subscription_id")
    if new_index not in indexes:
        op.create_index(
            new_index,
            "users",
            ["subscription_id"],
            unique=True,
        )

    # ---- DROP OLD BROKEN COLUMN ----
    if "subscription_idsubscription_id" in columns:
        op.drop_column("users", "subscription_idsubscription_id")


def downgrade() -> None:
    # forward-only, downgrade nieobsługiwany
    pass
