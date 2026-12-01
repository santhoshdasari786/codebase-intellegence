import time
from collections.abc import Callable, Iterator
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.factory import create_app
from archives import zip_bytes
from fakes import FakeEmbedder, FakeGitHub
from fixtures.code import express_app, fastapi_app

BASE = "/api/v1/repositories"


def archive(files: dict[str, str]) -> bytes:
    return zip_bytes([(path, text.encode()) for path, text in files.items()])


@pytest.fixture(scope="module")
def app_client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, str, str]]:
    """Two indexed repositories, shared by the reading tests."""

    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue] - never read this machine's .env
        data_dir=tmp_path_factory.mktemp("data"),
    )
    app = create_app(settings, github=FakeGitHub(), embedder=FakeEmbedder())
    with TestClient(app, base_url="http://localhost") as client:
        ids: list[str] = []
        for name, files in (("py", fastapi_app.FILES), ("js", express_app.FILES)):
            response = client.post(f"{BASE}/zip", files={"file": (f"{name}.zip", archive(files))})
            ids.append(response.json()["id"])
            wait(client, ids[-1])
        yield client, ids[0], ids[1]


def wait(client: TestClient, repository: str) -> Any:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        body = client.get(f"{BASE}/{repository}").json()
        if body["latest_job"]["status"] not in ("queued", "running"):
            assert body["state"] == "ready", body
            return body
        time.sleep(0.02)
    raise AssertionError("indexing did not finish")


def get(client: TestClient, url: str, **params: Any) -> Any:
    response = client.get(f"{BASE}/{url}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def all_pages(client: TestClient, url: str, **params: Any) -> list[Any]:
    items: list[Any] = []
    cursor = None
    for _ in range(200):
        query = params | ({"cursor": cursor} if cursor else {})
        body = get(client, url, **query)
        items += body["items"]
        cursor = body["next_cursor"]
        if cursor is None:
            return items
    raise AssertionError("pages did not end")


Client = tuple[TestClient, str, str]


def file_id(client: TestClient, repository: str, path: str) -> str:
    files = get(client, f"{repository}/files")["files"]
    return next(item["id"] for item in files if item["path"] == path)


def test_the_tree_lists_indexed_files_in_path_order(app_client: Client) -> None:
    client, py, _ = app_client

    files = get(client, f"{py}/files")["files"]

    assert [item["path"] for item in files] == sorted(fastapi_app.FILES)
    main = next(item for item in files if item["path"] == "app/main.py")
    assert main["language"] == "python"
    assert main["parse_status"] == "parsed"


def test_a_file_has_content_and_symbols(app_client: Client) -> None:
    client, py, _ = app_client

    body = get(client, f"{py}/files/{file_id(client, py, 'app/main.py')}")

    assert body["content"] == fastapi_app.FILES["app/main.py"]
    assert body["line_count"] == body["content"].count("\n")
    assert body["redaction_count"] == 0
    names = [symbol["qualified_name"] for symbol in body["symbols"]]
    assert names == ["app.main", "health", "register", "version"]
    health = body["symbols"][1]
    assert (health["kind"], health["line_start"], health["line_end"]) == ("function", 15, 17)
    assert health["path"] == "app/main.py"


def test_symbols_are_found_by_exact_name(app_client: Client) -> None:
    client, py, _ = app_client

    found = all_pages(client, f"{py}/symbols", q="orderservice")
    nothing = all_pages(client, f"{py}/symbols", q="Order")

    assert [(item["name"], item["kind"]) for item in found] == [("OrderService", "class")]
    assert nothing == []


def test_symbol_search_pages_and_filters_by_kind(app_client: Client) -> None:
    client, py, _ = app_client

    paged = all_pages(client, f"{py}/symbols", q="users", limit=1)
    modules = all_pages(client, f"{py}/symbols", q="users", kind="module")

    assert [(s["kind"], s["path"]) for s in paged] == [
        ("module", "app/routes/users.py"),
        ("function", "app/routes/users.py"),
    ]
    assert [s["kind"] for s in modules] == ["module"]


def test_endpoints_with_supported_frameworks(app_client: Client) -> None:
    client, py, _ = app_client

    body = get(client, f"{py}/endpoints", limit=100)

    assert body["supported_frameworks"] == ["fastapi", "flask", "express"]
    rows = {
        (e["method"], e["path"], e["handler"], e["file_path"], e["resolved"]) for e in body["items"]
    }
    assert rows == fastapi_app.ENDPOINTS
    paged = all_pages(client, f"{py}/endpoints", limit=3)
    assert [e["id"] for e in paged] == [e["id"] for e in body["items"]]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"method": "delete"}, 1),
        ({"q": "orders"}, 4),
        ({"q": "ORDERS", "method": "PUT"}, 1),
        ({"q": "health"}, 1),
        ({"q": "%"}, 0),
        ({"q": "nothing-here"}, 0),
    ],
)
def test_endpoint_filters(app_client: Client, params: dict[str, str], expected: int) -> None:
    client, py, _ = app_client

    assert len(all_pages(client, f"{py}/endpoints", **params)) == expected


def test_dependencies_with_their_manifest(app_client: Client) -> None:
    client, py, js = app_client

    found = all_pages(client, f"{py}/dependencies", limit=2)

    assert {(d["name"], d["constraint"], d["scope"]) for d in found} == fastapi_app.DEPENDENCIES
    first = next(d for d in found if d["name"] == "fastapi")
    assert first["ecosystem"] == "pypi"
    assert first["manifest_path"] == "pyproject.toml"
    assert first["line_start"] == 4
    detail = get(client, f"{py}/files/{first['manifest_file_id']}")
    assert "fastapi" in detail["content"].split("\n")[first["line_start"] - 1]
    peers = all_pages(client, f"{js}/dependencies", scope="peer")
    assert [d["name"] for d in peers] == ["react"]
    assert [d["name"] for d in all_pages(client, f"{py}/dependencies", q="PYD")] == ["pydantic"]


def test_the_files_importing_a_dependency(app_client: Client) -> None:
    client, py, _ = app_client
    fastapi = next(d for d in all_pages(client, f"{py}/dependencies") if d["name"] == "fastapi")

    found = all_pages(client, f"{py}/dependencies/{fastapi['id']}/files", limit=1)

    assert [item["path"] for item in found] == [
        "app/main.py",
        "app/routes/orders.py",
        "app/routes/users.py",
    ]
    assert all(item["resolution"] == "package" for item in found)


def test_relationships_of_a_file(app_client: Client) -> None:
    client, py, _ = app_client
    settings = file_id(client, py, "app/settings.py")
    main = file_id(client, py, "app/main.py")

    of_main = get(client, f"{py}/files/{main}/relationships")
    of_settings = get(client, f"{py}/files/{settings}/relationships")

    outgoing = {(i["raw_target"], i["resolution"], i["target_path"]) for i in of_main["imports"]}
    assert (".", "file", "app/settings.py") in outgoing
    assert ("logging", "stdlib", None) in outgoing
    assert {i["path"] for i in of_main["imports"]} == {"app/main.py"}
    assert of_main["imported_by"] == []
    assert [i["path"] for i in of_settings["imported_by"]] == [
        "app/main.py",
        "app/routes/orders.py",
    ]


@pytest.mark.parametrize(
    "url",
    ["files", "symbols?q=x", "endpoints", "dependencies", "skipped-files"],
)
def test_unknown_repositories_are_not_found(app_client: Client, url: str) -> None:
    client, _, _ = app_client

    assert client.get(f"{BASE}/{uuid4()}/{url}").status_code == 404


def test_identifiers_of_another_repository_are_refused(app_client: Client) -> None:
    client, py, js = app_client
    foreign_file = file_id(client, js, "src/server.ts")
    foreign_dependency = all_pages(client, f"{js}/dependencies")[0]["id"]

    for url in (
        f"{py}/files/{foreign_file}",
        f"{py}/files/{foreign_file}/relationships",
        f"{py}/dependencies/{foreign_dependency}/files",
        f"{py}/files/{uuid4()}",
        f"{py}/dependencies/{uuid4()}/files",
    ):
        response = client.get(f"{BASE}/{url}")
        assert response.status_code == 404, url
        assert response.json()["code"] == "not_found"


@pytest.mark.parametrize(
    "url",
    [
        "symbols",
        "symbols?q=",
        "symbols?q=x&kind=other",
        "symbols?q=x&limit=101",
        "endpoints?cursor=bad",
        "endpoints?q=" + "x" * 300,
        "dependencies?scope=other",
        "files/not-an-id",
    ],
)
def test_bad_parameters(app_client: Client, url: str) -> None:
    client, py, _ = app_client

    assert client.get(f"{BASE}/{py}/{url}").status_code == 422


def test_a_repository_that_is_not_ready(make_settings: Callable[..., Settings]) -> None:
    app = create_app(make_settings(), github=FakeGitHub(), run_jobs=False)
    with TestClient(app, base_url="http://localhost") as client:
        repository = client.post(f"{BASE}/github", json={"url": "https://github.com/o/r"}).json()[
            "id"
        ]

        for url in ("files", "symbols?q=x", "endpoints", "dependencies"):
            response = client.get(f"{BASE}/{repository}/{url}")
            assert response.status_code == 409, url
            assert response.json()["code"] == "repository_not_ready"
        assert client.get(f"{BASE}/{repository}/files/{uuid4()}").status_code == 404
