"""
Database models.

Three tables:
- customers: one row per paying (or trial) account
- api_keys: one or more keys per customer; the key itself is hashed at
  rest, never stored plaintext, so a DB leak doesn't leak usable keys
- usage_records: one row per successful scan, used both for quota
  enforcement (count this month) and future billing/metering
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    func,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class PlanTier(str, enum.Enum):
    """
    Hard-coded plan tiers for now. Values are monthly scan quotas.
    When Stripe lands, a customer's `plan` will get set/changed by webhook
    handlers instead of manually, but the enforcement logic in
    quota.py doesn't need to change.
    """

    FREE = "free"
    STARTER = "starter"
    PRO = "pro"

    @property
    def monthly_quota(self) -> int:
        return {
            PlanTier.FREE: 10,
            PlanTier.STARTER: 100,
            PlanTier.PRO: 1000,
        }[self]


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    plan: Mapped[PlanTier] = mapped_column(
        Enum(PlanTier, name="plan_tier"), default=PlanTier.FREE, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    api_keys: Mapped[list["ApiKey"]] = relationship(back_populates="customer")


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    # SHA-256 hex digest of the actual key. The plaintext key is shown to
    # the customer exactly once at creation time and never persisted.
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # First 8 chars of the plaintext key, stored for display purposes only
    # ("key ending in ...", admin lookup) - not enough to reconstruct or
    # brute-force the full key.
    key_prefix: Mapped[str] = mapped_column(String(8))
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    customer: Mapped["Customer"] = relationship(back_populates="api_keys")

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None


class UsageRecord(Base):
    __tablename__ = "usage_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("customers.id"), index=True)
    api_key_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("api_keys.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    # Wall-clock time the request spent queued + processing, for future
    # capacity planning - not used for billing.
    duration_ms: Mapped[int] = mapped_column(Integer)
    succeeded: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        Index("ix_usage_records_customer_succeeded_created", "customer_id", "succeeded", "created_at"),
    )

