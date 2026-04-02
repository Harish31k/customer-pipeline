# Customer Data Pipeline

A 3-service data pipeline that ingests customer data from a Flask mock server into PostgreSQL via a FastAPI pipeline service.

```
Flask Mock Server (port 5000)
        ↓  (HTTP / paginated fetch)
FastAPI Pipeline Service (port 8000)
        ↓  (SQLAlchemy upsert)
PostgreSQL (port 5432)
```

---

## Project Structure

```
customer-pipeline/
├── docker-compose.yml
├── README.md
├── mock-server/
│   ├── app.py                  # Flask REST API
│   ├── data/customers.json     # 22 seed customers
│   ├── Dockerfile
│   └── requirements.txt
└── pipeline-service/
    ├── main.py                 # FastAPI app + endpoints
    ├── database.py             # SQLAlchemy engine & session
    ├── models/
    │   └── customer.py         # ORM model
    ├── services/
    │   └── ingestion.py        # Fetch + upsert logic
    ├── Dockerfile
    └── requirements.txt
```

---

## Prerequisites

- Docker Desktop (running)
- Docker Compose v2+

---

## Quick Start

```bash
# 1. Clone / enter the project directory
cd customer-pipeline

# 2. Build and start all services
docker-compose up -d --build

# 3. Wait ~15 seconds for services to become healthy, then verify
docker-compose ps
```

---

## API Reference

### Flask Mock Server — `http://localhost:5000`

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/customers?page=1&limit=10` | Paginated customer list |
| GET | `/api/customers/{id}` | Single customer by ID |

**Example — list customers (page 1, 5 per page):**
```bash
curl "http://localhost:5000/api/customers?page=1&limit=5"
```

**Example — single customer:**
```bash
curl "http://localhost:5000/api/customers/CUST-001"
```

**Paginated response shape:**
```json
{
  "data": [...],
  "total": 22,
  "page": 1,
  "limit": 5,
  "total_pages": 5
}
```

---

### FastAPI Pipeline Service — `http://localhost:8000`

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| POST | `/api/ingest` | Fetch all Flask data → upsert to PostgreSQL |
| GET | `/api/customers?page=1&limit=10` | Paginated results from DB |
| GET | `/api/customers/{id}` | Single customer from DB |
| GET | `/docs` | Swagger UI (auto-generated) |
| GET | `/redoc` | ReDoc UI |

**Example — trigger ingestion:**
```bash
curl -X POST http://localhost:8000/api/ingest
# {"status":"success","records_processed":22}
```

**Example — query from DB:**
```bash
curl "http://localhost:8000/api/customers?page=1&limit=5"
curl "http://localhost:8000/api/customers/CUST-001"
```

---

## Testing All Endpoints

```bash
# Health checks
curl http://localhost:5000/api/health
curl http://localhost:8000/api/health

# Flask — paginated list
curl "http://localhost:5000/api/customers?page=1&limit=5"

# Flask — single customer
curl http://localhost:5000/api/customers/CUST-001

# Flask — 404 test
curl http://localhost:5000/api/customers/CUST-999

# Ingest data into PostgreSQL
curl -X POST http://localhost:8000/api/ingest

# Pipeline — paginated list from DB
curl "http://localhost:8000/api/customers?page=1&limit=5"

# Pipeline — single customer from DB
curl http://localhost:8000/api/customers/CUST-001

# Pipeline — 404 test
curl http://localhost:8000/api/customers/CUST-999
```

---

## Stopping Services

```bash
docker-compose down          # stop containers
docker-compose down -v       # stop + delete postgres volume
```

---

## Design Decisions

| Area | Choice | Reason |
|------|--------|--------|
| Flask server | Gunicorn (2 workers) | Production-grade WSGI |
| FastAPI server | Uvicorn (2 workers) | Async-ready ASGI |
| Upsert strategy | `INSERT ... ON CONFLICT DO UPDATE` | Idempotent — safe to call `/api/ingest` multiple times |
| Pagination fetch | Auto-walks all pages | Pipeline is decoupled from page size |
| DB healthcheck | `pg_isready` | Services only start after Postgres is accepting connections |
| Mock server healthcheck | `curl /api/health` | Pipeline waits until Flask is fully up |
