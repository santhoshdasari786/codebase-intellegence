import time
from collections.abc import Callable, Iterator
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.factory import create_app
from archives import zip_bytes
from fakes import FakeEmbedder, FakeGitHub

BASE = "/api/v1/repositories"
ARCHIVE = zip_bytes(
    [("a.py", b"x"), (".env", b"A=1"), ("b.png", b"\x00"), ("node_modules/x.js", b"1")]
)


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub(archive=ARCHIVE)


@pytest.fixture
def client(make_settings: Callable[..., Settings], github: FakeGitHub) -> Iterator[TestClient]:
    app = create_app(make_settings(), github=github, embedder=FakeEmbedder())
    with TestClient(app, base_url="http://localhost") as client:
        yield client


def finished(client: TestClient, repository_id: str) -> Any:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get(f"{BASE}/{repository_id}").json()
        if body["latest_job"]["status"] not in ("queued", "running"):
            return body
        time.sleep(0.01)
    raise AssertionError("the job did not finish")


def add(client: TestClient) -> Any:
    response = client.post(f"{BASE}/github", json={"url": "https://github.com/o/r"})
    return finished(client, response.json()["id"])


def test_the_running_application_indexes_a_repository(client: TestClient) -> None:
    body = add(client)

    assert body["state"] == "ready"
    assert body["current"]["files_indexed"] == 1
    assert body["current"]["skipped"] == {
        "secret_file": 1,
        "binary": 1,
        "dependency_dir": 1,
    }


def test_skipped_files_are_listed_by_path(client: TestClient) -> None:
    repository = add(client)["id"]

    first = client.get(f"{BASE}/{repository}/skipped-files", params={"limit": 2}).json()
    second = client.get(
        f"{BASE}/{repository}/skipped-files",
        params={"limit": 2, "cursor": first["next_cursor"]},
    ).json()

    assert first["items"] + second["items"] == [
        {"path": ".env", "reason": "secret_file"},
        {"path": "b.png", "reason": "binary"},
        {"path": "node_modules/x.js", "reason": "dependency_dir"},
    ]
    assert second["next_cursor"] is None


def test_skipped_files_can_be_filtered(client: TestClient) -> None:
    repository = add(client)["id"]

    body = client.get(f"{BASE}/{repository}/skipped-files", params={"reason": "binary"}).json()

    assert body == {"items": [{"path": "b.png", "reason": "binary"}], "next_cursor": None}


@pytest.mark.parametrize(
    "params", [{"reason": "other"}, {"limit": 0}, {"limit": 101}, {"cursor": "%%"}]
)
def test_bad_parameters(client: TestClient, params: dict[str, Any]) -> None:
    repository = add(client)["id"]

    response = client.get(f"{BASE}/{repository}/skipped-files", params=params)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_an_unknown_repository(client: TestClient) -> None:
    assert client.get(f"{BASE}/{uuid4()}/skipped-files").status_code == 404


def test_a_repository_that_is_not_ready(client: TestClient, github: FakeGitHub) -> None:
    github.download_error = AppError(ErrorCode.SOURCE_FETCH_FAILED)
    body = add(client)

    response = client.get(f"{BASE}/{body['id']}/skipped-files")

    assert body["state"] == "failed"
    assert body["latest_job"]["error"]["code"] == "source_fetch_failed"
    assert body["latest_job"]["stage"] == "fetching"
    assert response.status_code == 409
    assert response.json()["code"] == "repository_not_ready"


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (ErrorCode.REPOSITORY_UNAVAILABLE, 404),
        (ErrorCode.REF_NOT_FOUND, 404),
        (ErrorCode.SOURCE_RATE_LIMITED, 429),
        (ErrorCode.SOURCE_FETCH_FAILED, 502),
    ],
)
def test_github_problems_are_reported_when_adding(
    client: TestClient, github: FakeGitHub, error: ErrorCode, status: int
) -> None:
    github.resolve_error = AppError(error)

    response = client.post(f"{BASE}/github", json={"url": "https://github.com/o/r"})

    assert response.status_code == status
    assert response.json()["code"] == error.value
    assert client.get(BASE).json()["items"] == []


def test_a_duplicate_is_reported_without_asking_github(
    client: TestClient, github: FakeGitHub
) -> None:
    add(client)
    asked = len(github.resolved)

    response = client.post(f"{BASE}/github", json={"url": "https://github.com/o/r"})

    assert response.status_code == 409
    assert len(github.resolved) == asked


def test_reindex_routes(client: TestClient) -> None:
    linked = add(client)["id"]
    uploaded = client.post(f"{BASE}/zip", files={"file": ("a.zip", zip_bytes())}).json()
    finished(client, uploaded["id"])

    again = client.post(f"{BASE}/{linked}/reindex")
    new_file = client.post(
        f"{BASE}/{uploaded['id']}/reindex/zip",
        files={"file": ("b.zip", zip_bytes([("n.py", b"n")]))},
    )

    assert again.status_code == 202
    assert again.json()["latest_job"]["kind"] == "reindex"
    assert new_file.status_code == 202
    assert finished(client, uploaded["id"])["latest_job"]["status"] == "succeeded"
    assert client.post(f"{BASE}/{uuid4()}/reindex").status_code == 404
