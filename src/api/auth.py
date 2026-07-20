"""
API key generation and authentication.

Keys look like: sk_live_<43 random url-safe chars>
Only the SHA-256 hash is ever stored; the plaintext is shown to the
customer exactly once, at creation time.
"""

from __future__ import annotations

import hashlib
import secrets

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_db
from .models import ApiKey, Customer

KEY_PREFIX = "sk_live_"


def generate_api_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_key(plaintext_key: str) -> str:
    return hashlib.sha256(plaintext_key.encode("utf-8")).hexdigest()


async def get_current_customer(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> tuple[Customer, ApiKey]:
    """
    FastAPI dependency: validates X-API-Key, returns (customer, api_key).
    Raises 401 for missing/invalid/revoked keys, 403 for a deactivated
    customer account - deliberately distinct from "key doesn't exist" so a
    customer support situation (suspended account) is distinguishable from
    a leaked/wrong key.
    """
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
        )

    key_hash = hash_key(x_api_key)
    result = await db.execute(select(ApiKey).where(ApiKey.key_hash == key_hash))
    api_key = result.scalar_one_or_none()

    if api_key is None or api_key.is_revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key",
        )

    result = await db.execute(select(Customer).where(Customer.id == api_key.customer_id))
    customer = result.scalar_one_or_none()

    if customer is None or not customer.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is not active",
        )

    return customer, api_key
