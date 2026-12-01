"""Entry point: `fastapi dev src/app/main.py` or `uvicorn app.main:app`."""

from app.factory import create_app

app = create_app()
