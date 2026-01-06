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

    if "tasks" not in inspector.get_table_names():
        return

    columns = {c["name"] for c in inspector.get_columns("tasks")}

    # ---- ADD pair ----
    if "pair" not in columns:
        op.add_column(
            "tasks",
            sa.Column("pair", sa.String(), nullable=False),
        )


def downgrade() -> None:
    # forward-only
    pass
