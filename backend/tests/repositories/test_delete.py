from pathlib import Path
from uuid import uuid4

import pytest

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.repositories.service import RepositoryService
from app.storage.database import Database
from archives import zip_bytes
from helpers import FakeUpload, execute


def rows_left(database: Database) -> dict[str, int]:
    """Row counts of every table, so tables added later are checked as well."""

    with database.connect() as connection:
        names = [
            row["name"]
            for row in connection.execute(
                "select name from sqlite_master where type = 'table' "
                "and name != 'schema_migration' and name not like 'sqlite_%'"
            )
            # The search indexes keep bookkeeping rows in tables of their own. The
            # indexes themselves are checked, and file bytes in the indexing tests.
            if not row["name"].startswith(("chunk_fts_", "chunk_vector_"))
        ]
        counts = {
            name: connection.execute(f'select count(*) from "{name}"').fetchone()[0]  # noqa: S608
            for name in names
        }
    return {name: count for name, count in counts.items() if count}


def files_left(settings: Settings) -> list[Path]:
    return [
        path for folder in ("uploads", "work") for path in (settings.data_dir / folder).rglob("*")
    ]


async def test_delete_removes_every_row_and_temporary_file(
    service: RepositoryService, database: Database, settings: Settings
) -> None:
    created = await service.create_zip(FakeUpload(zip_bytes()), None)
    assert created.latest_job is not None
    repository_id = str(created.repository.id)
    execute(
        database,
        "insert into repository_version (id, repository_id, status, revision, embedding_model, "
        "embedding_dimensions) values (1, ?, 'current', 'r', 'voyage-code-4', 1024)",
        repository_id,
    )
    execute(database, "update repository set current_version_id = 1")
    execute(database, "update ingestion_job set version_id = 1, status = 'running'")
    work = settings.data_dir / "work" / str(created.latest_job.id) / "src"
    work.mkdir(parents=True)
    (work / "a.py").write_text("x")
    (settings.data_dir / "uploads" / f"{created.latest_job.id}.zip.part").write_bytes(b"x")

    await service.delete(created.repository.id)

    assert rows_left(database) == {}
    assert files_left(settings) == []


async def test_delete_leaves_other_repositories_alone(
    service: RepositoryService, settings: Settings
) -> None:
    doomed = await service.create_zip(FakeUpload(zip_bytes()), None)
    kept = await service.create_zip(FakeUpload(zip_bytes([("b.py", b"b")])), None)
    assert kept.latest_job is not None

    await service.delete(doomed.repository.id)

    assert [item.repository.id for item in (await service.list_page(None, 30)).items] == [
        kept.repository.id
    ]
    assert [path.name for path in files_left(settings)] == [f"{kept.latest_job.id}.zip"]


async def test_the_same_source_can_be_added_again_after_delete(
    service: RepositoryService,
) -> None:
    first = await service.create_github("https://github.com/o/r", None)
    await service.delete(first.repository.id)

    again = await service.create_github("https://github.com/o/r", None)

    assert again.repository.id != first.repository.id


async def test_a_deletion_that_could_not_finish_hides_the_repository(
    service: RepositoryService,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created = await service.create_zip(FakeUpload(zip_bytes()), None)

    def refuse(path: Path, missing_ok: bool = False) -> None:
        raise PermissionError("locked")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", refuse)
        with pytest.raises(PermissionError):
            await service.delete(created.repository.id)

    with pytest.raises(AppError):
        await service.get(created.repository.id)
    assert (await service.list_page(None, 30)).items == []
    with database.connect() as connection:
        row = connection.execute("select delete_requested_at from repository").fetchone()
    assert row["delete_requested_at"] is not None

    # Asking again finishes the job.
    await service.delete(created.repository.id)
    assert rows_left(database) == {}
    assert files_left(settings) == []


async def test_adding_a_source_whose_deletion_is_unfinished_completes_it(
    service: RepositoryService,
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = await service.create_zip(FakeUpload(zip_bytes()), None)

    def refuse(path: Path, missing_ok: bool = False) -> None:
        raise PermissionError("locked")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", refuse)
        with pytest.raises(PermissionError):
            await service.delete(first.repository.id)

    again = await service.create_zip(FakeUpload(zip_bytes()), None)

    assert again.repository.id != first.repository.id
    assert again.latest_job is not None
    assert rows_left(database) == {"repository": 1, "ingestion_job": 1}
    assert [path.name for path in files_left(settings)] == [f"{again.latest_job.id}.zip"]


async def test_deleting_an_unknown_repository_is_not_found(service: RepositoryService) -> None:
    with pytest.raises(AppError) as caught:
        await service.delete(uuid4())

    assert caught.value.code is ErrorCode.NOT_FOUND
