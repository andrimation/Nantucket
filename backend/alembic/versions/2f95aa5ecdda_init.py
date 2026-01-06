"""init

Revision ID: 2f95aa5ecdda
Revises: 41ac6b114a45
Create Date: 2025-12-01 17:49:12.348665
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "2f95aa5ecdda"
down_revision: Union[str, Sequence[str], None] = "41ac6b114a45"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    tables = inspector.get_table_names()
    if "users" not in tables:
        return

    columns = {c["name"] for c in inspector.get_columns("users")}
    indexes = {i["name"] for i in inspector.get_indexes("users")}

    # ---- ADD COLUMNS ----
    if "stripe_customer_id" not in columns:
        op.add_column(
            "users",
            sa.Column("stripe_customer_id", sa.String(), nullable=True),
        )

    if "subscription_status" not in columns:
        op.add_column(
            "users",
            sa.Column("subscription_status", sa.String(), nullable=True),
        )

    # ---- DROP OLD INDEX ----
    old_index = op.f("ix_users_paymentDate")
    if old_index in indexes:
        op.drop_index(old_index, table_name="users")

    # ---- CREATE NEW INDEXES ----
    new_index_1 = op.f("ix_users_stripe_customer_id")
    if new_index_1 not in indexes:
        op.create_index(
            new_index_1,
            "users",
            ["stripe_customer_id"],
            unique=True,
        )

    new_index_2 = op.f("ix_users_subscription_status")
    if new_index_2 not in indexes:
        op.create_index(
            new_index_2,
            "users",
            ["subscription_status"],
            unique=True,
        )

    # ---- DROP OLD COLUMN ----
    if "paymentDate" in columns:
        op.drop_column("users", "paymentDate")


def downgrade() -> None:
    # Celowo puste — downgrade w tym projekcie nie ma sensu
    pass
