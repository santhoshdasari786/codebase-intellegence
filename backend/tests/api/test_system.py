from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.factory import create_app
from app.storage.database import Database

MakeSettings = Callable[..., Settings]
CONFIGURED: dict[str, Any] = {
    "voyage_apikey": "voyage-secret-value",
    "claude_code_oauth_token": "oauth-secret-value",
}


@pytest.fixture
def claude(tmp_path: Path) -> Path:
    """A stand-in CLI that must never be run."""

    path = tmp_path / "claude"
    path.write_text("#!/bin/sh\nexit 99\n")
    path.chmod(0o755)
    return path


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    return folder


@pytest.fixture
def start(
    make_settings: MakeSettings, claude: Path, home: Path
) -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def build(**values: Any) -> TestClient:
        values = {"claude_bin": str(claude), **CONFIGURED, **values}
        client = TestClient(create_app(make_settings(**values)), base_url="http://localhost")
        client.__enter__()
        clients.append(client)
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)


def test_health(start: Callable[..., TestClient]) -> None:
    response = start().get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_when_everything_works(start: Callable[..., TestClient]) -> None:
    response = start().get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {
        "ready": True,
        "checks": {
            "database": "ok",
            "vector_search": "ok",
            "search_service": "ok",
            "answer_service": "ok",
        },
    }


@pytest.mark.parametrize(
    ("check", "method"),
    [("database", "check_database"), ("vector_search", "check_vector_search")],
)
def test_not_ready_when_storage_fails(
    start: Callable[..., TestClient],
    monkeypatch: pytest.MonkeyPatch,
    check: str,
    method: str,
) -> None:
    client = start()

    def fail(_: Database) -> bool:
        return False

    monkeypatch.setattr(Database, method, fail)

    response = client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json()["ready"] is False
    assert response.json()["checks"][check] == "failed"


@pytest.mark.parametrize(
    ("values", "check"),
    [
        ({"voyage_apikey": None}, "search_service"),
        ({"claude_code_oauth_token": None}, "answer_service"),
        ({"claude_bin": "/nonexistent/claude"}, "answer_service"),
        ({"llm_provider": "api"}, "answer_service"),
    ],
)
def test_not_ready_when_a_setting_is_missing(
    start: Callable[..., TestClient], values: dict[str, Any], check: str
) -> None:
    response = start(**values).get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json()["checks"][check] == "not_configured"


def test_a_machine_sign_in_replaces_the_token(start: Callable[..., TestClient], home: Path) -> None:
    (home / ".claude.json").write_text("{}")

    response = start(claude_code_oauth_token=None).get("/api/v1/ready")

    assert response.status_code == 200


def test_api_provider_does_not_need_the_cli(start: Callable[..., TestClient]) -> None:
    client = start(llm_provider="api", anthropic_api_key="k", claude_bin="/nonexistent")

    assert client.get("/api/v1/ready").status_code == 200


def test_system_information(start: Callable[..., TestClient]) -> None:
    response = start().get("/api/v1/system")

    assert response.status_code == 200
    body = response.json()
    assert body["llm_model"] == "claude-opus-5-5"
    assert body["embedding_model"] == "voyage-code-4"
    assert body["sends_code_externally"] is True
    assert body["questions_enabled"] is True
    assert body["missing_settings"] == []
    assert body["limits"]["max_zip_bytes"] == 100 * 1024 * 1024
    assert body["limits"]["max_question_chars"] == 2000
    assert body["supported_languages"] == ["python", "javascript", "typescript"]
    assert body["supported_frameworks"] == ["fastapi", "flask", "express"]
    assert "secret-value" not in response.text


def test_system_names_missing_settings(start: Callable[..., TestClient]) -> None:
    body = start(voyage_apikey=None, claude_code_oauth_token=None).get("/api/v1/system").json()

    assert body["questions_enabled"] is False
    assert body["missing_settings"] == ["VOYAGE_APIKEY", "CLAUDE_CODE_OAUTH_TOKEN"]


def test_unknown_api_paths_are_not_found(start: Callable[..., TestClient]) -> None:
    response = start().get("/api/v1/nothing")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_openapi_lists_the_system_schemas(start: Callable[..., TestClient]) -> None:
    schema = start().get("/openapi.json").json()

    assert {"Health", "Readiness", "SystemInfo", "Limits"} <= set(schema["components"]["schemas"])


@pytest.fixture
def static_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "static"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text("<title>app</title>")
    (folder / "assets" / "main.js").write_text("console.log(1)")
    (tmp_path / "outside.txt").write_text("outside")
    return folder


def test_the_built_web_app_is_served(start: Callable[..., TestClient], static_dir: Path) -> None:
    client = start(static_dir=static_dir)

    assert client.get("/").text == "<title>app</title>"
    assert client.get("/repositories/123").text == "<title>app</title>"
    assert client.get("/assets/main.js").text == "console.log(1)"
    assert client.get("/api/v1/nothing").json()["code"] == "not_found"
    assert client.get("/api").status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/../outside.txt",
        "/%2e%2e/outside.txt",
        "/assets/%2e%2e/%2e%2e/outside.txt",
        "/%2Fetc%2Fpasswd",
    ],
)
def test_files_outside_the_web_app_are_not_served(
    start: Callable[..., TestClient], static_dir: Path, path: str
) -> None:
    response = start(static_dir=static_dir).get(path)

    assert "outside" not in response.text
    assert "root:" not in response.text


def test_a_missing_asset_is_not_found(start: Callable[..., TestClient], static_dir: Path) -> None:
    assert start(static_dir=static_dir).get("/assets/old.js").status_code == 404
