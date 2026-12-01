"""A made-up Flask application and what analysis must find in it."""

FILES: dict[str, str] = {
    "requirements.txt": """# runtime
flask==3.0.0
requests[socks]>=2.31 ; python_version >= "3.9"
-r requirements/extra.txt
--index-url https://example.invalid/simple
git+https://example.invalid/lib.git#egg=privatelib
long-name>=1,\\
    <2
""",
    "requirements/extra.txt": "gunicorn\n",
    "requirements-dev.txt": "pytest\nflask==3.0.0\n",
    "shop/__init__.py": """from flask import Flask

from shop.views import api, pages

app = Flask(__name__)
app.register_blueprint(api, url_prefix="/v1")
app.register_blueprint(pages)


@app.route("/")
def home():
    return "home"


app.add_url_rule("/ping", "ping", view_func=lambda: "pong", methods=["GET", "POST"])
""",
    "shop/views.py": """import os

from flask import Blueprint

api = Blueprint("api", __name__, url_prefix="/replaced")
pages = Blueprint("pages", __name__, url_prefix="/pages")


@api.route("/items", methods=["GET", "POST"])
def items():
    return []


@api.get("/items/<int:item_id>")
def item(item_id):
    return item_id


@pages.route(f"/{os.environ['SECTION']}")
def section():
    return ""


@pages.post("/contact")
def contact():
    return ""
""",
}

ENDPOINTS: set[tuple[str, str, str, str, bool]] = {
    ("GET", "/", "home", "shop/__init__.py", True),
    ("GET", "/ping", "", "shop/__init__.py", True),
    ("POST", "/ping", "", "shop/__init__.py", True),
    ("GET", "/v1/items", "items", "shop/views.py", True),
    ("POST", "/v1/items", "items", "shop/views.py", True),
    ("GET", "/v1/items/<int:item_id>", "item", "shop/views.py", True),
    ("GET", "f\"/{os.environ['SECTION']}\"", "section", "shop/views.py", False),
    ("POST", "/pages/contact", "contact", "shop/views.py", True),
}

DEPENDENCIES: set[tuple[str, str | None, str]] = {
    ("flask", "==3.0.0", "runtime"),
    ("requests", ">=2.31", "runtime"),
    ("privatelib", "@ git+https://example.invalid/lib.git#egg=privatelib", "runtime"),
    ("long-name", "<2,>=1", "runtime"),
    ("gunicorn", None, "runtime"),
    ("pytest", None, "development"),
    ("flask", "==3.0.0", "development"),
}
