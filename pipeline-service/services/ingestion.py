import os
import logging
from datetime import datetime, date
from decimal import Decimal

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert

from models.customer import Customer

logger = logging.getLogger(__name__)

MOCK_SERVER_URL = os.getenv("MOCK_SERVER_URL", "http://mock-server:5000")
FETCH_PAGE_SIZE = 10  # How many records to fetch per page from Flask


def _parse_customer(raw: dict) -> dict:
    """Coerce raw JSON fields into proper Python types for SQLAlchemy."""
    dob = raw.get("date_of_birth")
    created = raw.get("created_at")
    balance = raw.get("account_balance")

    return {
        "customer_id": raw["customer_id"],
        "first_name": raw["first_name"],
        "last_name": raw["last_name"],
        "email": raw["email"],
        "phone": raw.get("phone"),
        "address": raw.get("address"),
        "date_of_birth": date.fromisoformat(dob) if dob else None,
        "account_balance": Decimal(str(balance)) if balance is not None else None,
        "created_at": datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None,
    }


def fetch_all_customers() -> list[dict]:
    """
    Fetch every customer from the Flask mock server, automatically
    walking through all pages.
    """
    all_customers: list[dict] = []
    page = 1

    with httpx.Client(base_url=MOCK_SERVER_URL, timeout=30) as client:
        while True:
            response = client.get(
                "/api/customers",
                params={"page": page, "limit": FETCH_PAGE_SIZE},
            )
            response.raise_for_status()
            payload = response.json()

            records = payload.get("data", [])
            all_customers.extend(records)

            total = payload.get("total", 0)
            total_pages = payload.get("total_pages", 1)

            logger.info(f"Fetched page {page}/{total_pages} — {len(records)} records")

            if page >= total_pages or not records:
                break
            page += 1

    logger.info(f"Total records fetched from mock server: {len(all_customers)}")
    return all_customers


def upsert_customers(db: Session, raw_customers: list[dict]) -> int:
    """
    Upsert customer records into PostgreSQL.
    Uses PostgreSQL INSERT ... ON CONFLICT DO UPDATE for true upsert semantics.
    Returns the number of records processed.
    """
    if not raw_customers:
        return 0

    parsed = [_parse_customer(c) for c in raw_customers]

    stmt = pg_insert(Customer).values(parsed)
    stmt = stmt.on_conflict_do_update(
        index_elements=["customer_id"],
        set_={
            "first_name": stmt.excluded.first_name,
            "last_name": stmt.excluded.last_name,
            "email": stmt.excluded.email,
            "phone": stmt.excluded.phone,
            "address": stmt.excluded.address,
            "date_of_birth": stmt.excluded.date_of_birth,
            "account_balance": stmt.excluded.account_balance,
            "created_at": stmt.excluded.created_at,
        },
    )

    db.execute(stmt)
    db.commit()

    logger.info(f"Upserted {len(parsed)} records into customers table")
    return len(parsed)
