"""Add composite index to UsageRecord

Revision ID: 201e3e8fa6c1
Revises: 358301abc622
Create Date: 2026-07-21 10:15:13.322581
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '201e3e8fa6c1'
down_revision: Union[str, None] = '358301abc622'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_usage_records_customer_succeeded_created",
        "usage_records",
        ["customer_id", "succeeded", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_usage_records_customer_succeeded_created", table_name="usage_records"
    )
