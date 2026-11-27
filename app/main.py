import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import auth, money
from app.core.database import engine
from app.core.exceptions import DomainError

logger = logging.getLogger("pocketledger")

app = FastAPI(
    title="PocketLedger",
    description=(
        "A simulated wallet and transaction API with a double-entry ledger. "
        "No real money. All amounts are integer kobo (₦1 = 100 kobo)."
    ),
    version="1.0.0",
)

app.include_router(auth.router)
app.include_router(money.router)


@app.exception_handler(DomainError)
def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
        headers=headers,
    )


@app.exception_handler(Exception)
def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Log the details server-side; never leak tracebacks (or secrets in them) to clients.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "Something went wrong."}},
    )


@app.get("/health", tags=["health"])
def health_check():
    """Liveness + readiness: also confirms the database is reachable."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=503, content={"status": "degraded", "database": "unreachable"}
        )
    return {"status": "ok", "database": "ok"}
