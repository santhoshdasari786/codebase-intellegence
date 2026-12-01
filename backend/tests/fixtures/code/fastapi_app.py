"""A made-up FastAPI service and what analysis must find in it."""

FILES: dict[str, str] = {
    "pyproject.toml": """[project]
name = "shop"
dependencies = [
    "fastapi>=0.115",
    "pydantic>=2",
    "PyYAML",
]

[project.optional-dependencies]
mail = ["aiosmtplib>=3"]

[dependency-groups]
dev = ["pytest>=8", { include-group = "lint" }]
lint = ["ruff==0.9.0"]
""",
    "app/__init__.py": "",
    "app/main.py": """import logging

import yaml
from fastapi import FastAPI

from app.routes import orders
from app.routes.users import router as users_router
from . import settings

app = FastAPI()
app.include_router(orders.router, prefix="/api")
app.include_router(users_router, prefix="/api/v2")


@app.get("/health")
def health():
    return {"ok": True}


def register(app: FastAPI):
    app.add_api_route("/version", version, methods=["GET", "HEAD"])


def version():
    return settings.VERSION
""",
    "app/settings.py": 'VERSION = "1"\nPREFIX = "/dynamic"\n',
    "app/routes/__init__.py": "",
    "app/routes/orders.py": """from fastapi import APIRouter

from ..services.orders import OrderService
from .. import settings
import missing_package

router = APIRouter(prefix="/orders")


@router.get("/")
def list_orders():
    return []


# Creates an order.
@router.post("")
async def create_order(payload: dict):
    return payload


@router.api_route("/{order_id}", methods=["PUT", "PATCH"])
def change_order(order_id: int):
    return order_id


@router.delete(settings.PREFIX + "/all")
def delete_all():
    return None
""",
    "app/routes/users.py": """from fastapi import APIRouter

router = APIRouter()
admin = APIRouter(prefix="/admin")
router.include_router(admin)


@admin.get("/users")
@admin.get("/people")
def users():
    return []


@cache.get("not-a-route")
def cached():
    return 1
""",
    "app/services/__init__.py": "",
    "app/services/orders.py": "import pydantic\n\n\nclass OrderService:\n    pass\n",
}

# method, path, handler, file, resolved
ENDPOINTS: set[tuple[str, str, str, str, bool]] = {
    ("GET", "/health", "health", "app/main.py", True),
    ("GET", "/version", "version", "app/main.py", True),
    ("HEAD", "/version", "version", "app/main.py", True),
    ("GET", "/api/orders/", "list_orders", "app/routes/orders.py", True),
    ("POST", "/api/orders", "create_order", "app/routes/orders.py", True),
    ("PUT", "/api/orders/{order_id}", "change_order", "app/routes/orders.py", True),
    ("PATCH", "/api/orders/{order_id}", "change_order", "app/routes/orders.py", True),
    ("DELETE", 'settings.PREFIX + "/all"', "delete_all", "app/routes/orders.py", False),
    ("GET", "/api/v2/admin/users", "users", "app/routes/users.py", True),
    ("GET", "/api/v2/admin/people", "users", "app/routes/users.py", True),
}

# name, constraint, scope
DEPENDENCIES: set[tuple[str, str | None, str]] = {
    ("fastapi", ">=0.115", "runtime"),
    ("pydantic", ">=2", "runtime"),
    ("PyYAML", None, "runtime"),
    ("aiosmtplib", ">=3", "optional"),
    ("pytest", ">=8", "development"),
    ("ruff", "==0.9.0", "development"),
}
