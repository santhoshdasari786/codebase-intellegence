"""Structured JSON logging with a trace id and secret redaction."""

import logging
import re
import sys
from collections.abc import Iterable, Mapping
from typing import TextIO, cast

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

REDACTED = "[redacted]"

# Field names that always hold a secret. Token counts such as `input_tokens` do not match.
_SECRET_NAME = re.compile(r"api_?key|secret|passw|authorization|cookie|(^|_)token$", re.IGNORECASE)
_SECRET_SHAPES = (
    r"sk-ant-[A-Za-z0-9_-]{8,}",
    r"\b(?:pa|al)-[A-Za-z0-9_-]{20,}",
    r"\bgh[pousr]_[A-Za-z0-9]{20,}",
    r"\bgithub_pat_[A-Za-z0-9_]{20,}",
    r"\bBearer\s+[A-Za-z0-9._~+/=-]{8,}",
)
_THIRD_PARTY_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi")


class _Redactor:
    def __init__(self, secrets: Iterable[str]) -> None:
        known = [re.escape(s) for s in sorted(secrets, key=len, reverse=True) if len(s) >= 6]
        self._pattern = re.compile("|".join([*known, *_SECRET_SHAPES]))

    def __call__(self, logger: WrappedLogger, method: str, event: EventDict) -> EventDict:
        return {key: self._clean(key, value) for key, value in event.items()}

    def _clean(self, name: str, value: object) -> object:
        if _SECRET_NAME.search(name):
            return REDACTED
        if isinstance(value, str):
            return self._pattern.sub(REDACTED, value)
        if isinstance(value, Mapping):
            items = cast("Mapping[object, object]", value).items()
            return {str(key): self._clean(str(key), item) for key, item in items}
        if isinstance(value, list | tuple | set):
            return [self._clean(name, item) for item in cast("Iterable[object]", value)]
        if value is None or isinstance(value, bool | int | float):
            return value
        # Anything else is turned into text first, so it cannot smuggle a secret.
        return self._pattern.sub(REDACTED, str(value))


def configure_logging(
    level: str, secrets: Iterable[str] = (), stream: TextIO | None = None
) -> None:
    """Send every log line, including library logs, to standard output as JSON."""

    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.format_exc_info,
    ]
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    handler = logging.StreamHandler(stream or sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                _Redactor(secrets),
                structlog.processors.JSONRenderer(),
            ],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in _THIRD_PARTY_LOGGERS:
        library = logging.getLogger(name)
        library.handlers = []
        library.propagate = True


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.stdlib.get_logger(name)
