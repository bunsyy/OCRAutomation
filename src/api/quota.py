"""
Monthly quota enforcement.

Quota is counted from usage_records: how many successful scans this
customer has this calendar month, compared against their plan's
monthly_quota. This is intentionally simple (no separate counter table to
keep in sync) - fine at low volume; if usage_records grows large, this is
the first place to add an index or a materialized counter.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Customer, UsageRecord


async def check_quota(db: AsyncSession, customer: Customer) -> None:
    """Raises 429 if the customer has hit their monthly quota."""
    month_start = datetime.now(timezone.utc).replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )

    result = await db.execute(
        select(func.count(UsageRecord.id)).where(
            UsageRecord.customer_id == customer.id,
            UsageRecord.created_at >= month_start,
            UsageRecord.succeeded.is_(True),
        )
    )
    used = result.scalar_one()
    quota = customer.plan.monthly_quota

    if used >= quota:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Monthly quota exceeded ({used}/{quota} scans used on the "
            f"{customer.plan.value} plan). Quota resets at the start of next month.",
        )


async def record_usage(
    db: AsyncSession,
    customer_id: uuid.UUID,
    api_key_id: uuid.UUID,
    duration_ms: int,
    succeeded: bool,
) -> None:
    db.add(
        UsageRecord(
            customer_id=customer_id,
            api_key_id=api_key_id,
            duration_ms=duration_ms,
            succeeded=succeeded,
        )
    )
    await db.commit()
