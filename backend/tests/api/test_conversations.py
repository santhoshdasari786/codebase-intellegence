"""Conversation routes, the question stream and the trace, over HTTP."""

import json
import sys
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
from fakes import FakeAnswerModel, FakeEmbedder, FakeGitHub, FakeReranker
from retrieval.support import FILES

API = "/api/v1"
QUESTION = "Where is `verify_password` defined?"


@pytest.fixture
def settings(make_settings: Callable[..., Settings]) -> Settings:
    return make_settings(
        voyage_apikey="voyage-test-key",
        claude_code_oauth_token="claude-test-token",
        claude_bin=sys.executable,
    )


@pytest.fixture
def model() -> FakeAnswerModel:
    model = FakeAnswerModel()
    model.cite_first("The check is in `verify_password`.")
    return model


@pytest.fixture
def client(settings: Settings, model: FakeAnswerModel) -> Iterator[TestClient]:
    app = create_app(
        settings,
        github=FakeGitHub(),
        embedder=FakeEmbedder(settings.embedding_model),
        reranker=FakeReranker(),
        answer_model=model,
    )
    with TestClient(app, base_url="http://localhost") as client:
        yield client


def add_repository(client: TestClient, files: dict[str, str] = FILES) -> str:
    data = zip_bytes([(path, text.encode()) for path, text in files.items()])
    response = client.post(
        f"{API}/repositories/zip", files={"file": ("shop.zip", data, "application/zip")}
    )
    identifier = response.json()["id"]
    for _ in range(500):
        if client.get(f"{API}/repositories/{identifier}").json()["state"] == "ready":
            return identifier
        time.sleep(0.02)
    raise AssertionError("indexing did not finish")


@pytest.fixture
def repository(client: TestClient) -> str:
    return add_repository(client)


@pytest.fixture
def conversation(client: TestClient, repository: str) -> str:
    response = client.post(f"{API}/repositories/{repository}/conversations", json={})
    assert response.status_code == 201
    return response.json()["id"]


def events(text: str) -> list[tuple[str, Any]]:
    found: list[tuple[str, Any]] = []
    for block in text.strip().split("\n\n"):
        name, data = block.split("\n")
        found.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return found


def ask(client: TestClient, conversation: str, **body: Any) -> Any:
    body.setdefault("content", QUESTION)
    return client.post(f"{API}/conversations/{conversation}/messages", json=body)


def test_the_stream_has_events_in_order(client: TestClient, conversation: str) -> None:
    response = ask(client, conversation)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-store"
    found = events(response.text)
    assert [name for name, _ in found] == [
        "started",
        "stage",
        "stage",
        "stage",
        "delta",
        "stage",
        "result",
    ]
    assert [data["stage"] for name, data in found if name == "stage"] == [
        "understanding",
        "retrieving",
        "generating",
        "checking",
    ]
    assert found[0][1]["trace_id"]
    answer = found[-1][1]
    assert answer["outcome"] == "answered"
    assert answer["citations"][0]["stale"] is False
    assert answer["citations"][0]["file_id"]
    assert "version_id" not in answer["citations"][0]


def test_a_failure_ends_the_stream_with_one_error(
    client: TestClient, conversation: str, model: FakeAnswerModel
) -> None:
    model.error = AppError(ErrorCode.ANSWER_SERVICE_UNAVAILABLE)

    found = events(ask(client, conversation).text)

    assert found[-1][0] == "error"
    assert found[-1][1]["code"] == "answer_service_unavailable"
    assert found[-1][1]["trace_id"] == found[0][1]["trace_id"]
    assert sum(name in ("result", "error") for name, _ in found) == 1


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"content": ""}, 422, "question_invalid"),
        ({"content": "x" * 2_001}, 422, "question_invalid"),
        ({"retry_of": str(uuid4())}, 422, "invalid_retry"),
        ({"endpoint_id": str(uuid4())}, 422, "unknown_endpoint"),
        ({"filters": {"file_kinds": ["nonsense"]}}, 422, "invalid_request"),
        ({"version_id": 1}, 422, "invalid_request"),
    ],
)
def test_bad_questions_are_refused_before_the_stream(
    client: TestClient, conversation: str, body: dict[str, Any], status: int, code: str
) -> None:
    response = ask(client, conversation, **body)

    assert response.status_code == status
    assert response.json()["code"] == code
    messages = client.get(f"{API}/conversations/{conversation}/messages").json()
    assert messages["items"] == []


def test_an_endpoint_of_this_repository_can_be_asked_about(
    client: TestClient, repository: str, conversation: str
) -> None:
    endpoint = client.get(f"{API}/repositories/{repository}/endpoints").json()["items"][0]

    found = events(ask(client, conversation, endpoint_id=endpoint["id"]).text)

    assert found[-1][0] == "result"


def test_an_endpoint_of_another_repository_is_refused(
    client: TestClient, conversation: str
) -> None:
    other = add_repository(
        client,
        {
            "main.py": "from fastapi import FastAPI\napp = FastAPI()\n\n"
            "@app.get('/x')\ndef x():\n    return 1\n"
        },
    )
    endpoint = client.get(f"{API}/repositories/{other}/endpoints").json()["items"][0]

    response = ask(client, conversation, endpoint_id=endpoint["id"])

    assert response.json()["code"] == "unknown_endpoint"


def test_missing_settings_answer_503(
    make_settings: Callable[..., Settings], model: FakeAnswerModel
) -> None:
    settings = make_settings()
    app = create_app(
        settings,
        github=FakeGitHub(),
        embedder=FakeEmbedder(settings.embedding_model),
        reranker=FakeReranker(),
        answer_model=model,
    )
    with TestClient(app, base_url="http://localhost") as client:
        repository = add_repository(client)
        conversation = client.post(
            f"{API}/repositories/{repository}/conversations", json={}
        ).json()["id"]

        response = ask(client, conversation)

    assert response.status_code == 503
    assert response.json()["code"] == "not_configured"
    assert "VOYAGE_APIKEY" in response.json()["details"]["missing"]


def test_another_website_cannot_ask(client: TestClient, conversation: str) -> None:
    response = client.post(
        f"{API}/conversations/{conversation}/messages",
        json={"content": QUESTION},
        headers={"Origin": "https://elsewhere.invalid"},
    )

    assert response.status_code == 403


def test_manage_conversations(client: TestClient, repository: str, conversation: str) -> None:
    ask(client, conversation)
    base = f"{API}/conversations/{conversation}"

    assert client.get(base).json()["title"] == QUESTION
    listed = client.get(f"{API}/repositories/{repository}/conversations").json()
    assert [c["id"] for c in listed["items"]] == [conversation]
    assert client.patch(base, json={"title": "Login"}).json()["title"] == "Login"
    for title in ("", "x" * 201):
        assert client.patch(base, json={"title": title}).status_code == 422
    assert client.delete(base).status_code == 204
    assert client.get(base).status_code == 404
    assert client.get(f"{base}/messages").status_code == 404
    assert ask(client, conversation).status_code == 404


@pytest.mark.parametrize("path", ["repositories/{}/conversations", "conversations/{}/messages"])
def test_page_limits(client: TestClient, repository: str, conversation: str, path: str) -> None:
    identifier = repository if path.startswith("repositories") else conversation
    url = f"{API}/{path.format(identifier)}"

    assert client.get(url, params={"limit": 100}).status_code == 200
    for query in ({"limit": 101}, {"limit": 0}, {"cursor": "nonsense"}):
        assert client.get(url, params=query).status_code == 422


def test_messages_load_in_pages(client: TestClient, conversation: str) -> None:
    ask(client, conversation)
    url = f"{API}/conversations/{conversation}/messages"

    first = client.get(url, params={"limit": 1}).json()
    second = client.get(url, params={"limit": 1, "cursor": first["next_cursor"]}).json()

    assert [first["items"][0]["role"], second["items"][0]["role"]] == ["assistant", "user"]
    assert second["next_cursor"] is None


def test_the_trace_stays_with_its_conversation(
    client: TestClient, repository: str, conversation: str
) -> None:
    answer = events(ask(client, conversation).text)[-1][1]
    other = client.post(f"{API}/repositories/{repository}/conversations", json={}).json()["id"]

    trace = client.get(f"{API}/conversations/{conversation}/messages/{answer['id']}/trace")
    crossed = client.get(f"{API}/conversations/{other}/messages/{answer['id']}/trace")

    assert trace.status_code == 200
    body = trace.json()
    assert body["citation_check"] == {"kept": 1, "removed": 0, "unsupported_blocks": 0}
    assert isinstance(body["estimated_cost_usd"], str)
    assert {c["service"] for c in body["usage"]} == {"embedding", "rerank", "answer"}
    assert "claude-test-token" not in trace.text
    assert crossed.status_code == 404


def test_answers_use_only_their_repository(
    client: TestClient, conversation: str, model: FakeAnswerModel
) -> None:
    add_repository(client, {"secret/other.py": "def verify_password():\n    return 'other'\n"})

    ask(client, conversation)

    paths = {source.path for source in model.requests[-1].sources}
    assert "app/auth.py" in paths
    assert "secret/other.py" not in paths


def test_the_stream_is_described_in_the_schema(settings: Settings) -> None:
    schema = create_app(settings).openapi()
    operation = schema["paths"]["/api/v1/conversations/{conversation_id}/messages"]["post"]

    assert "text/event-stream" in operation["responses"]["200"]["content"]
