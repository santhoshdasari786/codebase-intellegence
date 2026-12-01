from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.factory import create_app
from archives import encrypted_zip, zip_bytes
from fakes import FakeGitHub

BASE = "/api/v1/repositories"
URL = "https://github.com/owner/repo"
ZIP_LIMIT = 2_000


@pytest.fixture
def settings(make_settings: Callable[..., Settings]) -> Settings:
    return make_settings(max_zip_bytes=ZIP_LIMIT, max_archive_files=3)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings, github=FakeGitHub(), run_jobs=False)
    with TestClient(app, base_url="http://localhost") as client:
        yield client


def upload(client: TestClient, data: bytes, filename: str = "demo.zip", **fields: str) -> Any:
    return client.post(
        f"{BASE}/zip", files={"file": (filename, data, "application/zip")}, data=fields
    )


def stored(settings: Settings) -> list[Path]:
    return list((settings.data_dir / "uploads").glob("*"))


def test_add_by_link(client: TestClient) -> None:
    response = client.post(f"{BASE}/github", json={"url": f"{URL}.git", "ref": "v1"})

    assert response.status_code == 202
    body = response.json()
    assert body["name"] == "owner/repo@v1"
    assert body["source_type"] == "github"
    assert body["source_url"] == URL
    assert body["ref"] == "v1"
    assert body["state"] == "queued"
    assert body["current"] is None
    assert body["latest_job"]["status"] == "queued"
    assert body["latest_job"]["stage"] is None
    assert body["latest_job"]["error"] is None
    assert body["created_at"].endswith("Z")
    assert client.get(f"{BASE}/{body['id']}").json() == body


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"url": "https://example.com/a/b"}, "invalid_repository_url"),
        ({"url": URL, "ref": "bad ref"}, "invalid_repository_url"),
        ({}, "invalid_request"),
        ({"url": "x" * 3000}, "invalid_request"),
        ({"url": URL, "token": "t"}, "invalid_request"),
    ],
)
def test_invalid_links(client: TestClient, payload: dict[str, str], code: str) -> None:
    response = client.post(f"{BASE}/github", json=payload)

    assert response.status_code == 422
    assert response.json()["code"] == code
    assert client.get(BASE).json()["items"] == []


def test_a_duplicate_names_the_existing_repository(client: TestClient) -> None:
    first = client.post(f"{BASE}/github", json={"url": URL}).json()

    response = client.post(f"{BASE}/github", json={"url": URL})

    assert response.status_code == 409
    assert response.json()["code"] == "duplicate_repository"
    assert response.json()["details"] == {"repository_id": first["id"]}


def test_add_by_zip(client: TestClient, settings: Settings) -> None:
    response = upload(client, zip_bytes(), name="My code")

    assert response.status_code == 202
    assert response.json()["name"] == "My code"
    assert response.json()["source_type"] == "zip"
    assert response.json()["state"] == "queued"
    assert len(stored(settings)) == 1


@pytest.mark.parametrize(
    ("data", "filename", "status", "code"),
    [
        (b"plain text", "demo.zip", 400, "invalid_archive"),
        (zip_bytes(), "demo.tar", 400, "invalid_archive"),
        (encrypted_zip(), "demo.zip", 400, "invalid_archive"),
        (zip_bytes([("a", b"1"), ("A", b"2")]), "demo.zip", 400, "invalid_archive"),
        (zip_bytes([("../a", b"1")]), "demo.zip", 400, "unsafe_archive"),
        (zip_bytes([(f"f{i}", b"x") for i in range(4)]), "demo.zip", 413, "limit_exceeded"),
        (zip_bytes([("big", b"x" * ZIP_LIMIT)]), "demo.zip", 413, "limit_exceeded"),
    ],
)
def test_a_rejected_zip_leaves_nothing(
    client: TestClient,
    settings: Settings,
    data: bytes,
    filename: str,
    status: int,
    code: str,
) -> None:
    response = upload(client, data, filename)

    assert response.status_code == status
    assert response.json()["code"] == code
    assert client.get(BASE).json()["items"] == []
    assert stored(settings) == []


def test_the_size_limit_names_its_value(client: TestClient) -> None:
    response = upload(client, zip_bytes([("big", b"x" * ZIP_LIMIT)]))

    assert response.json()["details"]["limit"] == "max_zip_bytes"
    assert response.json()["details"]["value"] == ZIP_LIMIT
    assert response.json()["details"]["actual"] > ZIP_LIMIT


@pytest.mark.parametrize("declared", [True, False])
def test_an_oversized_request_is_cut_off_early(
    client: TestClient, settings: Settings, declared: bool
) -> None:
    boundary = "x-boundary"
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
        'filename="big.zip"\r\nContent-Type: application/zip\r\n\r\n'
    ).encode()
    body = head + b"x" * 500_000 + f"\r\n--{boundary}--\r\n".encode()
    sent: list[int] = []

    def chunks() -> Iterator[bytes]:
        for start in range(0, len(body), 10_000):
            sent.append(start)
            yield body[start : start + 10_000]

    headers = {"content-type": f"multipart/form-data; boundary={boundary}"}
    if declared:
        headers["content-length"] = str(len(body))

    response = client.post(f"{BASE}/zip", content=chunks(), headers=headers)

    assert response.status_code == 413
    assert response.json()["code"] == "limit_exceeded"
    assert stored(settings) == []


@pytest.mark.parametrize(
    "request_values",
    [
        {"data": {"name": "x"}},
        {"data": {"file": "text, not a file"}},
        {"json": {"file": "x"}},
        {"content": b"--broken", "headers": {"content-type": "multipart/form-data; boundary=b"}},
        {"content": b"x", "headers": {"content-type": "multipart/form-data"}},
    ],
)
def test_a_request_without_a_file_is_invalid(
    client: TestClient, request_values: dict[str, Any]
) -> None:
    response = client.post(f"{BASE}/zip", **request_values)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_list_pages(client: TestClient) -> None:
    for number in range(3):
        client.post(f"{BASE}/github", json={"url": f"{URL}{number}"})

    first = client.get(BASE, params={"limit": 2}).json()
    second = client.get(BASE, params={"limit": 2, "cursor": first["next_cursor"]}).json()

    assert [item["name"] for item in first["items"]] == ["owner/repo2", "owner/repo1"]
    assert [item["name"] for item in second["items"]] == ["owner/repo0"]
    assert second["next_cursor"] is None


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"cursor": "bad"}])
def test_list_refuses_bad_paging(client: TestClient, params: dict[str, Any]) -> None:
    response = client.get(BASE, params=params)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_get_and_delete_unknown(client: TestClient) -> None:
    for response in (client.get(f"{BASE}/{uuid4()}"), client.delete(f"{BASE}/{uuid4()}")):
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"


def test_an_identifier_must_be_well_formed(client: TestClient) -> None:
    assert client.get(f"{BASE}/not-an-id").status_code == 422


def test_delete(client: TestClient, settings: Settings) -> None:
    created = upload(client, zip_bytes()).json()

    response = client.delete(f"{BASE}/{created['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"{BASE}/{created['id']}").status_code == 404
    assert stored(settings) == []


def test_another_website_cannot_upload(client: TestClient, settings: Settings) -> None:
    response = client.post(
        f"{BASE}/zip",
        files={"file": ("demo.zip", zip_bytes())},
        headers={"origin": "https://evil.example"},
    )

    assert response.status_code == 403
    assert stored(settings) == []


def test_the_api_description_covers_the_upload(client: TestClient) -> None:
    document = client.get("/openapi.json").json()

    body = document["paths"][f"{BASE}/zip"]["post"]["requestBody"]["content"]
    assert "multipart/form-data" in body
    assert {"Repository", "JobStatus", "VersionSummary", "GitHubRepositoryCreate"} <= set(
        document["components"]["schemas"]
    )
