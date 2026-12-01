"""Shared test setup: no network, no real settings from this machine."""

import socket
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from app.core.settings import Settings
from app.jobs.stop import NoJobs
from app.repositories.service import RepositoryService
from app.storage.database import Database
from app.storage.migrate import migrate
from fakes import FakeGitHub

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class NetworkBlockedError(RuntimeError):
    """A unit test tried to reach the network."""


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refuse every internet connection and name lookup."""

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def guard(sock: socket.socket, address: Any) -> None:
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            raise NetworkBlockedError(f"network blocked in unit tests: {address!r}")

    def connect(sock: socket.socket, address: Any) -> None:
        guard(sock, address)
        real_connect(sock, address)

    def connect_ex(sock: socket.socket, address: Any) -> int:
        guard(sock, address)
        return real_connect_ex(sock, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if host is not None and host not in _LOCAL_HOSTS:
            raise NetworkBlockedError(f"name lookup blocked in unit tests: {host!r}")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove every setting variable so the developer's environment cannot leak in."""

    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def make_settings(tmp_path: Path) -> Callable[..., Settings]:
    """Build settings from arguments only; `.env` files are never read."""

    def build(**values: Any) -> Settings:
        values.setdefault("data_dir", tmp_path / "data")
        return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]

    return build


@pytest.fixture
def settings(make_settings: Callable[..., Settings]) -> Settings:
    return make_settings()


@pytest.fixture
def database(settings: Settings) -> Iterator[Database]:
    database = Database(settings.data_dir / "app.db")
    migrate(database)
    yield database
    database.close()


@pytest.fixture
def service(database: Database, settings: Settings) -> RepositoryService:
    return RepositoryService(database, settings, FakeGitHub(), NoJobs())
