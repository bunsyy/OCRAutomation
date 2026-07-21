"""
Manual admin commands, since there's no signup UI yet.

    python -m api.admin_cli create-customer alice@example.com --plan starter
    python -m api.admin_cli create-key <customer_id> --label "alice's key"
    python -m api.admin_cli list-customers
"""

from __future__ import annotations

import argparse
import asyncio
import uuid

from sqlalchemy import select

from .auth import generate_api_key, hash_key
from .db import SessionLocal
from .models import ApiKey, Customer, PlanTier


async def create_customer(email: str, plan: str) -> None:
    async with SessionLocal() as db:
        customer = Customer(email=email, plan=PlanTier(plan))
        db.add(customer)
        await db.commit()
        await db.refresh(customer)
        print(f"Created customer {customer.id} ({customer.email}, plan={customer.plan.value})")


async def create_key(customer_id: str, label: str | None) -> None:
    async with SessionLocal() as db:
        result = await db.execute(select(Customer).where(Customer.id == uuid.UUID(customer_id)))
        customer = result.scalar_one_or_none()
        if customer is None:
            print(f"No customer with id {customer_id}")
            return

        plaintext_key = generate_api_key()
        api_key = ApiKey(
            customer_id=customer.id,
            key_hash=hash_key(plaintext_key),
            key_prefix=plaintext_key[:8],
            label=label,
        )
        db.add(api_key)
        await db.commit()

        print(f"API key for {customer.email}:")
        print(f"  {plaintext_key}")
        print("This is shown only once - store it now. Only its hash is kept in the database.")


async def list_customers() -> None:
    async with SessionLocal() as db:
        result = await db.execute(select(Customer))
        for customer in result.scalars():
            print(f"{customer.id}  {customer.email:<40} plan={customer.plan.value:<8} active={customer.is_active}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="admin_cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_create_customer = subparsers.add_parser("create-customer")
    p_create_customer.add_argument("email")
    p_create_customer.add_argument(
        "--plan", choices=[p.value for p in PlanTier], default=PlanTier.FREE.value
    )

    p_create_key = subparsers.add_parser("create-key")
    p_create_key.add_argument("customer_id")
    p_create_key.add_argument("--label", default=None)

    subparsers.add_parser("list-customers")

    args = parser.parse_args()

    if args.command == "create-customer":
        asyncio.run(create_customer(args.email, args.plan))
    elif args.command == "create-key":
        asyncio.run(create_key(args.customer_id, args.label))
    elif args.command == "list-customers":
        asyncio.run(list_customers())


if __name__ == "__main__":
    main()
