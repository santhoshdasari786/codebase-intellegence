from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.security import install_security
from app.core.errors import install_error_handling
from app.core.settings import Settings

MakeSettings = Callable[..., Settings]


@pytest.fixture
def app(make_settings: MakeSettings) -> FastAPI:
    app = FastAPI()
    install_security(app, make_settings())
    install_error_handling(app)

    @app.get("/thing")
    def read() -> str:
        return "ok"

    @app.api_route("/thing", methods=["POST", "PUT", "PATCH", "DELETE"])
    def change() -> str:
        return "changed"

    return app


def client_for(app: FastAPI, base_url: str = "http://localhost:8000") -> TestClient:
    return TestClient(app, base_url=base_url)


@pytest.mark.parametrize(
    "base_url", ["http://localhost:8000", "http://127.0.0.1:8000", "http://localhost"]
)
def test_allowed_hosts_are_served(app: FastAPI, base_url: str) -> None:
    assert client_for(app, base_url).get("/thing").status_code == 200


@pytest.mark.parametrize(
    "host",
    ["evil.example", "evil.example:8000", "localhost.evil.example", "127.0.0.2", ""],
)
def test_other_host_names_are_refused(app: FastAPI, host: str) -> None:
    response = client_for(app).get("/thing", headers={"host": host})

    assert response.status_code == 400
    assert response.json()["code"] == "forbidden_request"
    assert response.json()["trace_id"]


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_changes_from_another_website_are_refused(app: FastAPI, method: str) -> None:
    response = client_for(app).request(method, "/thing", headers={"origin": "https://evil.example"})

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden_request"


@pytest.mark.parametrize(
    "origin", ["null", "http://localhost:3000", "https://localhost:8000", "localhost:8000"]
)
def test_changes_need_the_same_origin(app: FastAPI, origin: str) -> None:
    response = client_for(app).post("/thing", headers={"origin": origin})

    assert response.status_code == 403


def test_changes_from_the_same_origin_are_allowed(app: FastAPI) -> None:
    response = client_for(app).post("/thing", headers={"origin": "http://localhost:8000"})

    assert response.status_code == 200


def test_changes_without_an_origin_are_allowed(app: FastAPI) -> None:
    assert client_for(app).post("/thing").status_code == 200


def test_security_headers_are_sent(app: FastAPI) -> None:
    headers = client_for(app).get("/thing").headers

    policy = headers["content-security-policy"]
    for part in (
        "default-src 'self'",
        "object-src 'none'",
        "frame-ancestors 'none'",
        "base-uri 'self'",
    ):
        assert part in policy
    assert "unsafe-inline" not in policy
    assert "unsafe-eval" not in policy
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["x-frame-options"] == "DENY"
    assert headers["cross-origin-resource-policy"] == "same-origin"


def test_refusals_carry_the_security_headers(app: FastAPI) -> None:
    response = client_for(app).get("/thing", headers={"host": "evil.example"})

    assert "content-security-policy" in response.headers


def test_there_is_no_cross_origin_access(app: FastAPI) -> None:
    response = client_for(app).options(
        "/thing",
        headers={"origin": "https://evil.example", "access-control-request-method": "POST"},
    )

    assert "access-control-allow-origin" not in response.headers
