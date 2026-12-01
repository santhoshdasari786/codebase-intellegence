from collections.abc import AsyncIterator, Callable
from pathlib import Path

import httpx
import pytest

from app.core.errors import AppError, ErrorCode
from app.jobs.stop import JobStopped, StopSignal
from app.sources.github import GitHubClient
from app.sources.github_url import parse_github_url

SHA = "a" * 40
SOURCE = parse_github_url("https://github.com/owner/repo", None)
Handler = Callable[[httpx.Request], httpx.Response]


def repo_response(**values: object) -> httpx.Response:
    return httpx.Response(200, json={"private": False, "default_branch": "main", **values})


def api(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if request.url.host == "codeload.github.com":
        return httpx.Response(200, content=b"PK\x05\x06" + b"\x00" * 18)
    if path == "/repos/owner/repo":
        return repo_response()
    if path.startswith("/repos/owner/repo/commits/"):
        return httpx.Response(200, text=SHA)
    return httpx.Response(404)


class Recorder:
    def __init__(self, handler: Handler = api) -> None:
        self.requests: list[httpx.Request] = []
        self.waits: list[float] = []
        self._handler = handler

    def client(self, timeout: float = 30) -> GitHubClient:
        def handle(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return self._handler(request)

        async def sleep(seconds: float) -> None:
            self.waits.append(seconds)

        return GitHubClient(
            timeout_seconds=timeout, transport=httpx.MockTransport(handle), sleep=sleep
        )


async def failure(recorder: Recorder, source: object = SOURCE) -> AppError:
    with pytest.raises(AppError) as caught:
        await recorder.client().resolve(source)  # type: ignore[arg-type]  # always a source
    return caught.value


async def test_resolve_reads_the_default_branch_and_its_commit() -> None:
    recorder = Recorder()

    assert await recorder.client().resolve(SOURCE) == SHA

    assert [request.url.path for request in recorder.requests] == [
        "/repos/owner/repo",
        "/repos/owner/repo/commits/main",
    ]
    assert all(request.url.host == "api.github.com" for request in recorder.requests)


async def test_a_ref_with_a_slash_is_sent_as_one_path_part() -> None:
    recorder = Recorder()
    source = parse_github_url("https://github.com/owner/repo", "feature/x")

    await recorder.client().resolve(source)

    assert recorder.requests[-1].url.raw_path.endswith(b"/commits/feature%2Fx")


async def test_no_credentials_are_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "should-not-be-used")
    recorder = Recorder()

    await recorder.client().resolve(SOURCE)

    for request in recorder.requests:
        assert "authorization" not in request.headers
        assert request.headers["user-agent"]


@pytest.mark.parametrize(
    "response", [httpx.Response(404), repo_response(private=True), httpx.Response(451)]
)
async def test_missing_or_private_repositories(response: httpx.Response) -> None:
    error = await failure(Recorder(lambda _: response))

    assert error.code is ErrorCode.REPOSITORY_UNAVAILABLE
    assert "ZIP" in error.message


@pytest.mark.parametrize("status", [404, 422])
async def test_a_missing_ref(status: int) -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status) if "commits" in request.url.path else repo_response()

    source = parse_github_url("https://github.com/owner/repo", "nope")
    error = await failure(Recorder(handle), source)

    assert error.code is ErrorCode.REF_NOT_FOUND


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(
            403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1796137200"}
        ),
        httpx.Response(429, headers={"retry-after": "60"}),
    ],
)
async def test_rate_limits_say_when_to_retry(response: httpx.Response) -> None:
    recorder = Recorder(lambda _: response)

    error = await failure(recorder)

    assert error.code is ErrorCode.SOURCE_RATE_LIMITED
    assert error.details["retry_at"]
    assert str(error.details["retry_at"]) in error.message
    assert len(recorder.requests) == 1


@pytest.mark.parametrize(
    "problem",
    [httpx.Response(500), httpx.Response(502), httpx.ConnectError("no"), httpx.ReadTimeout("t")],
    ids=["500", "502", "connect", "timeout"],
)
async def test_passing_failures_are_retried_twice(
    problem: httpx.Response | Exception,
) -> None:
    def handle(_: httpx.Request) -> httpx.Response:
        if isinstance(problem, Exception):
            raise problem
        return problem

    recorder = Recorder(handle)

    error = await failure(recorder)

    assert error.code is ErrorCode.SOURCE_FETCH_FAILED
    assert len(recorder.requests) == 3
    assert len(recorder.waits) == 2


async def test_a_retry_can_succeed() -> None:
    answers = iter([httpx.Response(502)])

    def handle(request: httpx.Request) -> httpx.Response:
        return next(answers, None) or api(request)

    assert await Recorder(handle).client().resolve(SOURCE) == SHA


async def test_the_configured_timeout_is_used() -> None:
    recorder = Recorder()

    await recorder.client(timeout=30).resolve(SOURCE)

    assert recorder.requests[0].extensions["timeout"]["read"] == 30


async def test_an_unexpected_commit_answer_is_refused() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if "commits" in request.url.path:
            return httpx.Response(200, text="<html>../../x</html>")
        return repo_response()

    assert (await failure(Recorder(handle))).code is ErrorCode.SOURCE_FETCH_FAILED


async def test_a_renamed_repository_is_followed() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/owner/repo":
            return httpx.Response(
                301, headers={"location": "https://api.github.com/repositories/1"}
            )
        if request.url.path == "/repositories/1":
            return repo_response()
        return api(request)

    assert await Recorder(handle).client().resolve(SOURCE) == SHA


@pytest.mark.parametrize(
    "location",
    [
        "https://evil.example/x",
        "http://api.github.com/repositories/1",
        "https://api.github.com.evil.example/x",
        "https://169.254.169.254/latest",
        "//evil.example/x",
    ],
)
async def test_redirects_to_other_places_are_refused(location: str) -> None:
    recorder = Recorder(lambda _: httpx.Response(302, headers={"location": location}))

    error = await failure(recorder)

    assert error.code is ErrorCode.SOURCE_FETCH_FAILED
    assert len(recorder.requests) == 1


async def test_endless_redirects_stop() -> None:
    recorder = Recorder(
        lambda _: httpx.Response(302, headers={"location": "https://api.github.com/again"})
    )

    assert (await failure(recorder)).code is ErrorCode.SOURCE_FETCH_FAILED
    assert len(recorder.requests) <= 5


async def download(
    recorder: Recorder, destination: Path, max_bytes: int = 1000, stop: StopSignal | None = None
) -> None:
    await recorder.client().download(SOURCE, SHA, destination, max_bytes, stop or StopSignal())


async def test_download_saves_the_archive_of_the_commit(tmp_path: Path) -> None:
    recorder = Recorder()

    await download(recorder, tmp_path / "source.zip")

    assert (tmp_path / "source.zip").read_bytes().startswith(b"PK")
    assert str(recorder.requests[0].url) == f"https://codeload.github.com/owner/repo/zip/{SHA}"


@pytest.mark.parametrize("declared", [True, False])
async def test_a_download_over_the_limit_is_cut_off(tmp_path: Path, declared: bool) -> None:
    def handle(_: httpx.Request) -> httpx.Response:
        if declared:
            return httpx.Response(200, content=b"x" * 5000)
        return httpx.Response(200, content=iter_chunks())

    async def iter_chunks() -> AsyncIterator[bytes]:
        for _ in range(50):
            yield b"x" * 100

    with pytest.raises(AppError) as caught:
        await download(Recorder(handle), tmp_path / "source.zip")

    assert caught.value.code is ErrorCode.LIMIT_EXCEEDED
    assert caught.value.details["limit"] == "max_zip_bytes"
    assert list(tmp_path.iterdir()) == []


async def test_a_failed_download_is_retried_then_leaves_nothing(tmp_path: Path) -> None:
    recorder = Recorder(lambda _: httpx.Response(503))

    with pytest.raises(AppError) as caught:
        await download(recorder, tmp_path / "source.zip")

    assert caught.value.code is ErrorCode.SOURCE_FETCH_FAILED
    assert len(recorder.requests) == 3
    assert list(tmp_path.iterdir()) == []


async def test_a_download_redirect_must_stay_on_github(tmp_path: Path) -> None:
    recorder = Recorder(
        lambda _: httpx.Response(302, headers={"location": "https://evil.example/a.zip"})
    )

    with pytest.raises(AppError):
        await download(recorder, tmp_path / "source.zip")

    assert len(recorder.requests) == 1


async def test_a_stopped_download_leaves_nothing(tmp_path: Path) -> None:
    stop = StopSignal()
    stop.request("delete")

    with pytest.raises(JobStopped):
        await download(Recorder(), tmp_path / "source.zip", stop=stop)

    assert list(tmp_path.iterdir()) == []
