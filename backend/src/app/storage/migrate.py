"""Apply numbered SQL files (`001_name.sql`) once each, in order."""

import re
import sqlite3
from pathlib import Path

from app.core.logging import get_logger
from app.storage.database import Database

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_FILE_NAME = re.compile(r"(\d{3,})_[a-z0-9_]+\.sql")


class MigrationError(RuntimeError):
    pass


def _find(folder: Path) -> dict[int, Path]:
    found: dict[int, Path] = {}
    for path in sorted(folder.glob("*.sql")):
        match = _FILE_NAME.fullmatch(path.name)
        if match is None:
            raise MigrationError(f"migration file name is not 001_name.sql: {path.name}")
        number = int(match.group(1))
        if number in found:
            raise MigrationError(f"two migrations share a number: {path.name}")
        found[number] = path
    return dict(sorted(found.items()))


def migrate(database: Database, folder: Path = MIGRATIONS_DIR) -> list[int]:
    """Apply pending migrations and return their numbers. Each one is all or nothing."""

    available = _find(folder)
    with database.connect() as connection:
        connection.execute(
            "create table if not exists schema_migration ("
            "number integer primary key, name text not null, "
            "applied_at text not null default current_timestamp)"
        )
        rows = connection.execute("select number from schema_migration")
        applied = {row["number"] for row in rows}
        pending = [number for number in available if number not in applied]
        if pending and applied and pending[0] < max(applied):
            raise MigrationError(
                f"{available[pending[0]].name} is numbered below an applied migration"
            )
        for number in pending:
            _apply(connection, number, available[number])
    return pending


def _apply(connection: sqlite3.Connection, number: int, path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    try:
        connection.executescript(f"begin immediate;\n{sql}")
        connection.execute(
            "insert into schema_migration (number, name) values (?, ?)", (number, path.name)
        )
        connection.execute("commit")
    except sqlite3.Error as error:
        if connection.in_transaction:
            connection.execute("rollback")
        raise MigrationError(f"migration {path.name} failed: {error}") from error
    get_logger(__name__).info("migration.applied", name=path.name)
