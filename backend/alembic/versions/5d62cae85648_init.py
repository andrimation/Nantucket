"""init

Revision ID: 5d62cae85648
Revises: 51e89bd06066
Create Date: 2025-12-04 18:43:54.173662
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "5d62cae85648"
down_revision: Union[str, Sequence[str], None] = "51e89bd06066"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    tables = set(inspector.get_table_names())

    # =======================
    # TASKS
    # =======================
    if "tasks" in tables:
        task_cols = {c["name"] for c in inspector.get_columns("tasks")}
        task_indexes = {i["name"] for i in inspector.get_indexes("tasks")}

        def add_task_col(name, col):
            if name not in task_cols:
                op.add_column("tasks", col)

        add_task_col("pair", sa.Column("pair", sa.String(), nullable=False))
        add_task_col("coinAmountToSell", sa.Column("coinAmountToSell", sa.Numeric(30, 18), nullable=False))
        add_task_col("coinAmountToBuyInTradeCurrency", sa.Column("coinAmountToBuyInTradeCurrency", sa.Numeric(38, 18), nullable=False))
        add_task_col("coinBuyOrSellPrice", sa.Column("coinBuyOrSellPrice", sa.Numeric(30, 18), nullable=False))
        add_task_col("currentProfitPercentage", sa.Column("currentProfitPercentage", sa.Float(), nullable=False))
        add_task_col("currentTrailingLevel", sa.Column("currentTrailingLevel", sa.Integer(), nullable=False))
        add_task_col("priceTickSize", sa.Column("priceTickSize", sa.Numeric(30, 18), nullable=False))
        add_task_col("ifOneSell", sa.Column("ifOneSell", sa.Boolean(), nullable=False))
        add_task_col("triggerBuyOrSell", sa.Column("triggerBuyOrSell", sa.Boolean(), nullable=False))
        add_task_col("coolDownStoper", sa.Column("coolDownStoper", sa.Integer(), nullable=False))
        add_task_col("sellOrBuy", sa.Column("sellOrBuy", sa.String(), nullable=False))
        add_task_col("minimumProfitPercentage", sa.Column("minimumProfitPercentage", sa.Float(), nullable=False))
        add_task_col("maximumBuyNegativePercentage", sa.Column("maximumBuyNegativePercentage", sa.Float(), nullable=False))
        add_task_col("SellLockLevelStep", sa.Column("SellLockLevelStep", sa.Float(), nullable=False))
        add_task_col("SellTriggerMinus", sa.Column("SellTriggerMinus", sa.Float(), nullable=False))
        add_task_col("SellStartLock", sa.Column("SellStartLock", sa.Float(), nullable=False))
        add_task_col("BuyLockLevelStep", sa.Column("BuyLockLevelStep", sa.Float(), nullable=False))
        add_task_col("BuyTriggerMinus", sa.Column("BuyTriggerMinus", sa.Float(), nullable=False))
        add_task_col("BuyStartLock", sa.Column("BuyStartLock", sa.Float(), nullable=False))

        if "ix_tasks_pair" not in task_indexes:
            op.create_index("ix_tasks_pair", "tasks", ["pair"], unique=False)

        if "ix_tasks_sellOrBuy" not in task_indexes:
            op.create_index("ix_tasks_sellOrBuy", "tasks", ["sellOrBuy"], unique=False)

        if "symbol" in task_cols:
            op.drop_column("tasks", "symbol")

        if "description" in task_cols:
            op.drop_column("tasks", "description")

    # =======================
    # USERS
    # =======================
    if "users" in tables:
        user_cols = {c["name"] for c in inspector.get_columns("users")}
        user_indexes = {i["name"] for i in inspector.get_indexes("users")}

        if "ix_users_userdata" in user_indexes:
            op.drop_index("ix_users_userdata", table_name="users")

        if "ix_users_subscription_status" in user_indexes:
            op.drop_index("ix_users_subscription_status", table_name="users")

        if "subscription_status" in user_cols:
            op.create_index(
                "ix_users_subscription_status",
                "users",
                ["subscription_status"],
                unique=False,
            )

        if "ix_users_subscription_type" in user_indexes:
            op.drop_index("ix_users_subscription_type", table_name="users")

        if "subscription_type" in user_cols:
            op.create_index(
                "ix_users_subscription_type",
                "users",
                ["subscription_type"],
                unique=False,
            )

        if "userdata" in user_cols:
            op.drop_column("users", "userdata")


def downgrade() -> None:
    # forward-only – downgrade celowo nieobsługiwany
    pass
