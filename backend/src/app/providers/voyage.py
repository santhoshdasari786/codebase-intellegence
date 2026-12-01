"""What the Voyage adapters share: the client, retries and failure messages."""

import asyncio
from collections.abc import Awaitable, Callable

import voyageai
from voyageai import error as voyage_error

from app.core.errors import AppError, ErrorCode
from app.core.logging import get_logger
from app.core.settings import Settings

RETRY_WAITS = (1.0, 4.0, 16.0)
Sleep = Callable[[float], Awaitable[None]]

_PASSING = (
    voyage_error.RateLimitError,
    voyage_error.ServiceUnavailableError,
    voyage_error.ServerError,
    voyage_error.Timeout,
    voyage_error.APIConnectionError,
    voyage_error.TryAgain,
    TimeoutError,
)


def voyage_client(settings: Settings) -> object | None:
    """The service's client, or None without a key. Retries are done here instead."""

    if settings.voyage_apikey is None:
        return None
    return voyageai.AsyncClient(  # pyright: ignore[reportPrivateImportUsage]
        api_key=settings.voyage_apikey.get_secret_value(),
        base_url=settings.voyage_base_url,
        timeout=settings.search_timeout_seconds,
        max_retries=0,
    )


def unavailable(reason: str) -> AppError:
    # The service's own message is left out: it can repeat the text that was sent.
    return AppError(
        ErrorCode.SEARCH_SERVICE_UNAVAILABLE, f"The search service is unavailable: {reason}."
    )


def not_configured() -> AppError:
    return AppError(
        ErrorCode.NOT_CONFIGURED, "Search is not set up: set VOYAGE_APIKEY and try again."
    )


async def with_retries[T](call: Callable[[], Awaitable[T]], sleep: Sleep = asyncio.sleep) -> T:
    log = get_logger(__name__)
    for attempt in range(len(RETRY_WAITS) + 1):
        try:
            return await call()
        except _PASSING as error:
            if attempt == len(RETRY_WAITS):
                raise unavailable("it kept failing") from error
            wait = RETRY_WAITS[attempt]
            log.warning(
                "provider.retry",
                service="voyage",
                attempt=attempt + 1,
                wait=wait,
                error=type(error).__name__,
            )
            await sleep(wait)
        except voyage_error.AuthenticationError as error:
            raise unavailable("it refused the API key") from error
        except Exception as error:
            log.error("provider.failed", service="voyage", error=type(error).__name__)
            raise unavailable("the request failed") from error
    raise AssertionError("unreachable")
