from fastapi import FastAPI

from app.orders import router as orders_router
from app.sessions import router as sessions_router

app = FastAPI(title="Shop")
app.include_router(sessions_router, prefix="/sessions")
app.include_router(orders_router, prefix="/orders")


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the process is running."""

    return {"status": "ok"}
