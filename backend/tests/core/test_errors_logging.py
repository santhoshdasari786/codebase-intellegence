import io
import json
import logging
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import AppError, ErrorCode, install_error_handling
from app.core.logging import configure_logging, get_logger

CaptureJson = Callable[[], list[dict[str, Any]]]


@pytest.fixture
def log_lines() -> CaptureJson:
    output = io.StringIO()
    configure_logging(level="INFO", secrets=["configured-secret-value"], stream=output)

    def read() -> list[dict[str, Any]]:
        lines = [json.loads(line) for line in output.getvalue().splitlines() if line]
        # The test client logs its own requests; they are not the application's.
        return [line for line in lines if "HTTP Request" not in line["event"]]

    return read


def build_app() -> FastAPI:
    app = FastAPI()
    install_error_handling(app)

    @app.get("/known")
    def known() -> None:
        raise AppError(ErrorCode.DUPLICATE_REPOSITORY, details={"repository_id": "abc"})

    @app.get("/unknown")
    def unknown() -> None:
        raise RuntimeError("internal detail /etc/passwd configured-secret-value")

    @app.get("/number/{value}")
    def number(value: int) -> int:
        get_logger("test").info("test.event", value=value)
        return value

    return app


@pytest.fixture
def client() -> TestClient:
    return TestClient(build_app())


def test_application_errors_use_the_error_body(client: TestClient) -> None:
    response = client.get("/known")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "duplicate_repository"
    assert body["message"]
    assert body["details"] == {"repository_id": "abc"}
    assert body["trace_id"]


def test_unexpected_errors_hide_internal_detail(client: TestClient, log_lines: CaptureJson) -> None:
    response = client.get("/unknown")

    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "internal_error"
    assert "passwd" not in response.text
    logged = [line for line in log_lines() if line["event"] == "request.failed"]
    assert logged[0]["trace_id"] == body["trace_id"]
    assert "RuntimeError" in logged[0]["exception"]
    assert "configured-secret-value" not in json.dumps(logged)


def test_invalid_input_uses_the_error_body(client: TestClient) -> None:
    response = client.get("/number/abc")

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"
    assert "abc" not in response.text


def test_unknown_routes_and_methods_use_the_error_body(client: TestClient) -> None:
    missing = client.get("/nowhere")
    wrong_method = client.post("/known")

    assert missing.status_code == 404
    assert missing.json()["code"] == "not_found"
    assert wrong_method.status_code == 405
    assert wrong_method.json()["code"] == "invalid_request"


def test_each_request_has_its_own_trace_id(client: TestClient, log_lines: CaptureJson) -> None:
    client.get("/number/1")
    client.get("/number/2")

    events = [line for line in log_lines() if line["event"] == "test.event"]
    assert [line["value"] for line in events] == [1, 2]
    assert events[0]["trace_id"] != events[1]["trace_id"]


def test_logs_are_json_with_level_and_time(log_lines: CaptureJson) -> None:
    get_logger("test").info("job.stage", stage="fetching")

    line = log_lines()[0]
    assert line["event"] == "job.stage"
    assert line["level"] == "info"
    assert line["timestamp"]


@pytest.mark.parametrize(
    "name",
    ["api_key", "voyage_apikey", "authorization", "password", "token", "oauth_token", "secret"],
)
def test_secret_fields_are_redacted(log_lines: CaptureJson, name: str) -> None:
    get_logger("test").info("event", **{name: "plain-value"}, nested={name: ["plain-value"]})

    assert "plain-value" not in json.dumps(log_lines())


def test_token_counts_are_not_redacted(log_lines: CaptureJson) -> None:
    get_logger("test").info("question.generated", input_tokens=12, output_tokens=34)

    line = log_lines()[0]
    assert (line["input_tokens"], line["output_tokens"]) == (12, 34)


@pytest.mark.parametrize(
    "value",
    [
        "configured-secret-value",
        "sk-ant-oat01-" + "a" * 40,
        "pa-" + "b" * 40,
        "ghp_" + "c" * 36,
        "Bearer abcdefghijklmnop",
    ],
)
def test_secret_values_inside_text_are_redacted(log_lines: CaptureJson, value: str) -> None:
    get_logger("test").info("event", detail=f"before {value} after")

    detail = log_lines()[0]["detail"]
    assert value not in detail
    assert detail.startswith("before ")
    assert detail.endswith(" after")


def test_standard_library_logs_are_redacted_too(log_lines: CaptureJson) -> None:
    logging.getLogger("uvicorn.error").warning("failed with %s", "configured-secret-value")

    line = log_lines()[0]
    assert "configured-secret-value" not in line["event"]
    assert line["level"] == "warning"


def test_debug_lines_are_dropped_at_info_level(log_lines: CaptureJson) -> None:
    get_logger("test").debug("question.text", text="private")

    assert log_lines() == []
