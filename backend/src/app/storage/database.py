"""SQLite connections: WAL, foreign keys, sqlite-vec, and a thread pool for async callers."""

import asyncio
import contextvars
import sqlite3
from collections.abc import Callable, Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path

import sqlite_vec  # pyright: ignore[reportMissingTypeStubs] - the package ships no types

from app.core.logging import get_logger

# A writer waits this long. Removing a large repository holds the lock for seconds.
BUSY_TIMEOUT_MS = 60_000


def _load_vector_extension(connection: sqlite3.Connection) -> None:
    connection.enable_load_extension(True)
    try:
        sqlite_vec.load(connection)
    finally:
        connection.enable_load_extension(False)


class Database:
    def __init__(self, path: Path, *, max_workers: int = 4) -> None:
        self.path = path
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="sqlite")

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection]:
        """A configured connection in autocommit mode, closed on exit."""

        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute(f"pragma busy_timeout = {BUSY_TIMEOUT_MS}")
            connection.execute("pragma journal_mode = wal")
            connection.execute("pragma synchronous = normal")
            connection.execute("pragma foreign_keys = on")
            # Deleted content is overwritten, so removed code does not linger on disk.
            connection.execute("pragma secure_delete = on")
            _load_vector_extension(connection)
            yield connection

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        """A write transaction that commits on success and rolls back on any error."""

        with self.connect() as connection:
            connection.execute("begin immediate")
            try:
                yield connection
            except BaseException:
                connection.execute("rollback")
                raise
            connection.execute("commit")

    async def run[T](self, work: Callable[[sqlite3.Connection], T]) -> T:
        """Run `work` with its own connection on a worker thread."""

        def call() -> T:
            with self.connect() as connection:
                return work(connection)

        return await self._on_worker(call)

    async def write[T](self, work: Callable[[sqlite3.Connection], T]) -> T:
        """Run `work` inside one write transaction on a worker thread."""

        def call() -> T:
            with self.transaction() as connection:
                return work(connection)

        return await self._on_worker(call)

    async def _on_worker[T](self, call: Callable[[], T]) -> T:
        context = contextvars.copy_context()
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, context.run, call)

    def checkpoint(self) -> None:
        """Move the write-ahead log into the database and empty it."""

        with self.connect() as connection:
            connection.execute("pragma wal_checkpoint(truncate)").fetchall()

    def check_database(self) -> bool:
        try:
            with self.connect() as connection:
                connection.execute("select count(*) from sqlite_master").fetchone()
        except (sqlite3.Error, OSError):
            get_logger(__name__).error("database.check_failed", exc_info=True)
            return False
        return True

    def check_vector_search(self) -> bool:
        try:
            with closing(sqlite3.connect(":memory:")) as connection:
                _load_vector_extension(connection)
                connection.execute("select vec_version()").fetchone()
        except (sqlite3.Error, AttributeError, OSError):
            get_logger(__name__).error("vector_search.check_failed", exc_info=True)
            return False
        return True

    def close(self) -> None:
        self._executor.shutdown(wait=True)
