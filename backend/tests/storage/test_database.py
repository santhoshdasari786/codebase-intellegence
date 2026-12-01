import sqlite3
import threading
from pathlib import Path

import pytest

from app.storage.database import Database
from app.storage.migrate import MigrationError, migrate


@pytest.fixture
def database(tmp_path: Path) -> Database:
    return Database(tmp_path / "nested" / "app.db")


def write(folder: Path, name: str, sql: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(sql)


def tables(database: Database) -> set[str]:
    with database.connect() as connection:
        rows = connection.execute("select name from sqlite_master where type='table'")
        return {row["name"] for row in rows}


def test_connections_are_configured(database: Database) -> None:
    with database.connect() as connection:
        assert connection.execute("pragma journal_mode").fetchone()[0] == "wal"
        assert connection.execute("pragma foreign_keys").fetchone()[0] == 1
        # Longer than removing a repository at the size limit takes.
        assert connection.execute("pragma busy_timeout").fetchone()[0] >= 60_000
        assert connection.execute("pragma secure_delete").fetchone()[0] == 1
        assert connection.execute("select vec_version()").fetchone()[0].startswith("v")


def test_further_extensions_cannot_be_loaded(database: Database) -> None:
    with database.connect() as connection, pytest.raises(sqlite3.OperationalError):
        connection.execute("select load_extension('anything')")


def test_foreign_keys_are_enforced(database: Database) -> None:
    with database.connect() as connection:
        connection.execute("create table a (id integer primary key)")
        connection.execute("create table b (a_id integer references a(id))")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("insert into b values (1)")


def test_a_failed_block_is_rolled_back(database: Database) -> None:
    with database.connect() as connection:
        connection.execute("create table a (id integer)")

    def insert_then_fail() -> None:
        with database.transaction() as connection:
            connection.execute("insert into a values (1)")
            raise RuntimeError("stop")

    with pytest.raises(RuntimeError):
        insert_then_fail()

    with database.connect() as connection:
        assert connection.execute("select count(*) from a").fetchone()[0] == 0


async def test_calls_run_outside_the_event_loop_thread(database: Database) -> None:
    def work(connection: sqlite3.Connection) -> int:
        connection.execute("select 1")
        return threading.get_ident()

    worker = await database.run(work)
    database.close()

    assert worker != threading.get_ident()


async def test_a_write_on_a_worker_thread_is_one_transaction(database: Database) -> None:
    with database.connect() as connection:
        connection.execute("create table a (id integer)")

    def insert_then_fail(connection: sqlite3.Connection) -> None:
        connection.execute("insert into a values (1)")
        raise RuntimeError("stop")

    with pytest.raises(RuntimeError):
        await database.write(insert_then_fail)
    await database.write(lambda connection: connection.execute("insert into a values (2)"))
    database.close()

    with database.connect() as connection:
        assert [row[0] for row in connection.execute("select id from a")] == [2]


def test_checks_report_a_working_database(database: Database) -> None:
    assert database.check_database()
    assert database.check_vector_search()


def test_checks_report_a_broken_database(tmp_path: Path) -> None:
    path = tmp_path / "app.db"
    path.write_bytes(b"not a database" * 100)

    assert not Database(path).check_database()


def test_migrations_run_in_numeric_order_once(database: Database, tmp_path: Path) -> None:
    folder = tmp_path / "migrations"
    write(folder, "010_third.sql", "create table c (b_id references b(id));")
    write(folder, "001_first.sql", "create table a (id integer primary key);")
    write(folder, "002_second.sql", "create table b (id references a(id));")

    assert migrate(database, folder) == [1, 2, 10]
    assert migrate(database, folder) == []
    assert {"a", "b", "c"} <= tables(database)


def test_only_new_migrations_are_applied(database: Database, tmp_path: Path) -> None:
    folder = tmp_path / "migrations"
    write(folder, "001_first.sql", "create table a (id integer);")
    migrate(database, folder)
    write(folder, "002_second.sql", "create table b (id integer);")

    assert migrate(database, folder) == [2]


def test_a_failed_migration_leaves_no_trace(database: Database, tmp_path: Path) -> None:
    folder = tmp_path / "migrations"
    write(folder, "001_first.sql", "create table a (id integer);")
    write(folder, "002_broken.sql", "create table b (id integer); insert into nowhere values (1);")

    with pytest.raises(MigrationError, match="002_broken"):
        migrate(database, folder)

    assert "a" in tables(database)
    assert "b" not in tables(database)
    (folder / "002_broken.sql").write_text("create table b (id integer);")
    assert migrate(database, folder) == [2]


@pytest.mark.parametrize(
    "names",
    [["001_a.sql", "001_b.sql"], ["first.sql"], ["1_short.sql"]],
)
def test_bad_migration_names_are_refused(
    database: Database, tmp_path: Path, names: list[str]
) -> None:
    folder = tmp_path / "migrations"
    for name in names:
        write(folder, name, "select 1;")

    with pytest.raises(MigrationError):
        migrate(database, folder)


def test_a_number_below_an_applied_one_is_refused(database: Database, tmp_path: Path) -> None:
    folder = tmp_path / "migrations"
    write(folder, "002_second.sql", "create table b (id integer);")
    migrate(database, folder)
    write(folder, "001_late.sql", "create table a (id integer);")

    with pytest.raises(MigrationError, match="001_late"):
        migrate(database, folder)


def test_the_packaged_migrations_apply(database: Database) -> None:
    migrate(database)

    assert "schema_migration" in tables(database)
