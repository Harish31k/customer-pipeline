import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from database import get_db, init_db
from models.customer import Customer
from services.ingestion import fetch_all_customers, upsert_customers

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Run DB migrations on startup."""
    logger.info("Initialising database tables...")
    init_db()
    logger.info("Database ready.")
    yield


app = FastAPI(
    title="Customer Data Pipeline",
    description="Ingests customer data from the Flask mock server into PostgreSQL.",
    version="1.0.0",
    lifespan=lifespan,
)


# ──────────────────────────────────────────────
# Health
# ──────────────────────────────────────────────

@app.get("/api/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "service": "pipeline-service"}


# ──────────────────────────────────────────────
# Ingest
# ──────────────────────────────────────────────

@app.post("/api/ingest", tags=["Pipeline"])
def ingest(db: Session = Depends(get_db)):
    """
    Fetch all customer records from the Flask mock server (handles
    pagination automatically) and upsert them into PostgreSQL.
    """
    try:
        raw_customers = fetch_all_customers()
    except httpx.RequestError as exc:
        logger.error(f"Failed to reach mock server: {exc}")
        raise HTTPException(
            status_code=502,
            detail=f"Cannot reach mock server: {exc}",
        )
    except httpx.HTTPStatusError as exc:
        logger.error(f"Mock server returned error: {exc.response.status_code}")
        raise HTTPException(
            status_code=502,
            detail=f"Mock server error {exc.response.status_code}",
        )

    records_processed = upsert_customers(db, raw_customers)

    return {
        "status": "success",
        "records_processed": records_processed,
    }


# ──────────────────────────────────────────────
# Customers (read from DB)
# ──────────────────────────────────────────────

@app.get("/api/customers", tags=["Customers"])
def list_customers(
    page: int = Query(default=1, ge=1, description="Page number (1-based)"),
    limit: int = Query(default=10, ge=1, le=100, description="Records per page"),
    db: Session = Depends(get_db),
):
    """Return paginated customer list from the database."""
    total = db.query(Customer).count()
    offset = (page - 1) * limit
    customers = (
        db.query(Customer)
        .order_by(Customer.customer_id)
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "data": [c.to_dict() for c in customers],
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": (total + limit - 1) // limit if total else 0,
    }


@app.get("/api/customers/{customer_id}", tags=["Customers"])
def get_customer(customer_id: str, db: Session = Depends(get_db)):
    """Return a single customer by customer_id or 404."""
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not customer:
        raise HTTPException(
            status_code=404,
            detail=f"Customer '{customer_id}' not found",
        )
    return {"data": customer.to_dict()}


# ──────────────────────────────────────────────
# Global exception handler
# ──────────────────────────────────────────────

@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    logger.exception("Unhandled exception")
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error"},
    )
