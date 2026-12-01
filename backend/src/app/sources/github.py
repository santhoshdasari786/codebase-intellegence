"""Read public repositories from GitHub, without credentials and only from GitHub hosts."""

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, urljoin, urlsplit

import httpx
from pydantic import BaseModel, ValidationError

from app.core.errors import AppError, ErrorCode
from app.core.logging import get_logger
from app.jobs.stop import StopSignal
from app.sources.github_url import GitHubSource
from app.sources.zip import limit_error

API = "https://api.github.com"
DOWNLOADS = "https://codeload.github.com"
ALLOWED_HOSTS = frozenset({"api.github.com", "codeload.github.com"})
ATTEMPTS = 3
MAX_REDIRECTS = 3
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
_COMMIT = re.compile(r"[0-9a-f]{40,64}")
_UNAVAILABLE = (
    "The repository was not found or is not public. "
    "Private code can be added as a ZIP file instead."
)


class RepositoryHost(Protocol):
    async def resolve(self, source: GitHubSource) -> str:
        """The commit id the source points at, after checking it is public."""
        ...

    async def download(
        self,
        source: GitHubSource,
        commit: str,
        destination: Path,
        max_bytes: int,
        stop: StopSignal,
    ) -> None: ...


class _RepositoryInfo(BaseModel):
    private: bool
    default_branch: str


class _Passing(Exception):
    """A failure that may not happen again."""


def _fetch_failed(reason: str) -> AppError:
    return AppError(
        ErrorCode.SOURCE_FETCH_FAILED,
        f"The repository could not be downloaded: {reason}. Try again.",
    )


def _retry_at(response: httpx.Response) -> str:
    reset = response.headers.get("x-ratelimit-reset", "")
    wait = response.headers.get("retry-after", "")
    if wait.isdecimal():
        moment = datetime.now(UTC) + timedelta(seconds=int(wait))
    elif reset.isdecimal():
        moment = datetime.fromtimestamp(int(reset), UTC)
    else:
        moment = datetime.now(UTC) + timedelta(hours=1)
    return moment.strftime("%Y-%m-%d %H:%M UTC")


def _check_status(response: httpx.Response, missing: AppError) -> None:
    status = response.status_code
    if status == 200:
        return
    limited = status == 429 or (
        status == 403
        and (
            response.headers.get("x-ratelimit-remaining") == "0"
            or "retry-after" in response.headers
        )
    )
    if limited:
        when = _retry_at(response)
        raise AppError(
            ErrorCode.SOURCE_RATE_LIMITED,
            f"GitHub is limiting requests. Try again after {when}.",
            details={"retry_at": when},
        )
    if status >= 500:
        raise _Passing(f"GitHub answered {status}")
    if status in (403, 404, 422, 451):
        raise missing
    raise _fetch_failed(f"GitHub answered {status}")


class GitHubClient:
    def __init__(
        self,
        *,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._timeout = timeout_seconds
        self._transport = transport
        self._sleep = sleep

    async def resolve(self, source: GitHubSource) -> str:
        base = f"{API}/repos/{quote(source.owner, safe='')}/{quote(source.repo, safe='')}"
        unavailable = AppError(ErrorCode.REPOSITORY_UNAVAILABLE, _UNAVAILABLE)
        async with self._client() as client:
            response = await self._with_retries(lambda: self._get(client, base, unavailable))
            try:
                info = _RepositoryInfo.model_validate_json(response.content)
            except ValidationError as error:
                raise _fetch_failed("GitHub sent an unexpected answer") from error
            if info.private:
                raise unavailable
            ref = source.ref or info.default_branch
            commit_url = f"{base}/commits/{quote(ref, safe='')}"
            missing = AppError(ErrorCode.REF_NOT_FOUND, "That branch, tag or commit was not found.")
            response = await self._with_retries(
                lambda: self._get(client, commit_url, missing, accept="application/vnd.github.sha")
            )
        commit = response.text.strip()
        if not _COMMIT.fullmatch(commit):
            raise _fetch_failed("GitHub sent an unexpected answer")
        return commit

    async def download(
        self,
        source: GitHubSource,
        commit: str,
        destination: Path,
        max_bytes: int,
        stop: StopSignal,
    ) -> None:
        url = f"{DOWNLOADS}/{quote(source.owner)}/{quote(source.repo)}/zip/{commit}"
        await asyncio.to_thread(destination.parent.mkdir, parents=True, exist_ok=True)

        async def attempt() -> None:
            stop.check()
            await self._save(client, url, destination, max_bytes, stop)

        async with self._client() as client:
            try:
                await self._with_retries(attempt)
            except BaseException:
                # Not awaited: it must also happen when the task is being cancelled.
                destination.unlink(missing_ok=True)  # noqa: ASYNC240
                raise

    def _client(self) -> httpx.AsyncClient:
        # No credentials, and redirects are followed by hand so each one is checked.
        return httpx.AsyncClient(
            timeout=self._timeout,
            transport=self._transport,
            follow_redirects=False,
            headers={"user-agent": "codebase-intelligence-assistant"},
        )

    async def _with_retries[T](self, call: Callable[[], Awaitable[T]]) -> T:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return await call()
            except (httpx.TransportError, _Passing) as error:
                if attempt == ATTEMPTS:
                    reason = (
                        "the request timed out"
                        if isinstance(error, httpx.TimeoutException)
                        else "GitHub could not be reached"
                    )
                    raise _fetch_failed(reason) from error
                wait = float(attempt)
                get_logger(__name__).warning(
                    "provider.retry", service="github", attempt=attempt, wait=wait
                )
                await self._sleep(wait)
        raise AssertionError("unreachable")

    async def _open(self, client: httpx.AsyncClient, url: str, accept: str) -> httpx.Response:
        """Send a GET and follow redirects that stay on GitHub. The caller closes it."""

        for _ in range(MAX_REDIRECTS + 1):
            request = client.build_request("GET", url, headers={"accept": accept})
            response = await client.send(request, stream=True)
            if response.status_code not in _REDIRECTS:
                return response
            await response.aclose()
            url = urljoin(url, response.headers.get("location", ""))
            target = urlsplit(url)
            if target.scheme != "https" or target.netloc not in ALLOWED_HOSTS:
                raise _fetch_failed("GitHub redirected to an unexpected address")
        raise _fetch_failed("GitHub redirected too many times")

    async def _get(
        self,
        client: httpx.AsyncClient,
        url: str,
        missing: AppError,
        accept: str = "application/vnd.github+json",
    ) -> httpx.Response:
        response = await self._open(client, url, accept)
        try:
            _check_status(response, missing)
            await response.aread()
        finally:
            await response.aclose()
        return response

    async def _save(
        self,
        client: httpx.AsyncClient,
        url: str,
        destination: Path,
        max_bytes: int,
        stop: StopSignal,
    ) -> None:
        response = await self._open(client, url, "application/zip")
        try:
            _check_status(response, AppError(ErrorCode.REPOSITORY_UNAVAILABLE, _UNAVAILABLE))
            declared = response.headers.get("content-length", "")
            if declared.isdecimal() and int(declared) > max_bytes:
                raise limit_error("max_zip_bytes", max_bytes, int(declared))
            size = 0
            with destination.open("wb") as target:
                async for chunk in response.aiter_bytes():
                    stop.check()
                    size += len(chunk)
                    if size > max_bytes:
                        raise limit_error("max_zip_bytes", max_bytes, size)
                    await asyncio.to_thread(target.write, chunk)
        finally:
            await response.aclose()
