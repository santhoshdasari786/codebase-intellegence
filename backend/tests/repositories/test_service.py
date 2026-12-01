import hashlib
import sqlite3
from uuid import UUID, uuid4

import pytest

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.repositories.models import VersionSummaryData
from app.repositories.service import RepositoryService
from app.storage.database import Database
from archives import zip_bytes
from helpers import FakeUpload, execute

URL = "https://github.com/Owner/Repo"


async def failure(awaitable: object) -> AppError:
    with pytest.raises(AppError) as caught:
        await awaitable  # type: ignore[misc]  # any awaitable from the service
    return caught.value


async def test_a_github_repository_is_stored_as_queued(service: RepositoryService) -> None:
    created = await service.create_github(f"{URL}.git", "v1")

    assert created.repository.name == "Owner/Repo@v1"
    assert created.repository.source_type == "github"
    assert created.repository.source_key == "owner/repo@v1"
    assert created.repository.source_url == URL
    assert created.repository.ref == "v1"
    assert created.state == "queued"
    assert created.current_version is None
    assert created.latest_job is not None
    assert created.latest_job.kind == "index"
    assert created.latest_job.status == "queued"
    assert created.latest_job.stage is None
    assert created.latest_job.trace_id
    assert await service.get(created.repository.id) == created


@pytest.mark.parametrize(
    "again", ["https://github.com/owner/repo", "https://github.com/OWNER/REPO.git"]
)
async def test_the_same_github_source_is_refused(service: RepositoryService, again: str) -> None:
    first = await service.create_github(URL, None)

    error = await failure(service.create_github(again, None))

    assert error.code is ErrorCode.DUPLICATE_REPOSITORY
    assert error.details == {"repository_id": str(first.repository.id)}
    assert len((await service.list_page(None, 30)).items) == 1


async def test_another_ref_is_another_repository(service: RepositoryService) -> None:
    await service.create_github(URL, None)
    await service.create_github(URL, "main")
    await service.create_github(URL, "Main")

    assert len((await service.list_page(None, 30)).items) == 3


async def test_a_zip_is_stored_under_its_job(
    service: RepositoryService, settings: Settings
) -> None:
    data = zip_bytes()

    created = await service.create_zip(FakeUpload(data, "My Project.ZIP"), None)

    assert created.repository.name == "My Project"
    assert created.repository.source_type == "zip"
    assert created.repository.source_key == hashlib.sha256(data).hexdigest()
    assert created.repository.source_url is None
    assert created.state == "queued"
    assert created.latest_job is not None
    stored = list((settings.data_dir / "uploads").iterdir())
    assert [path.name for path in stored] == [f"{created.latest_job.id}.zip"]
    assert stored[0].read_bytes() == data


@pytest.mark.parametrize(
    ("filename", "requested", "expected"),
    [
        ("demo.zip", "  Chosen name  ", "Chosen name"),
        ("demo.zip", "   ", "demo"),
        ("C:\\folder\\demo.zip", None, "demo"),
        ("../../demo.zip", None, "demo"),
        (".zip", None, "repository"),
        (None, "Named", "Named"),
        (f"{'n' * 300}.zip", None, "n" * 200),
        ("de\x07mo\n.zip", None, "demo"),
    ],
)
async def test_zip_names(
    service: RepositoryService, filename: str | None, requested: str | None, expected: str
) -> None:
    data = zip_bytes([("a.py", f"{filename}{requested}".encode())])
    upload = FakeUpload(data, filename if filename is not None else "x.zip")

    assert (await service.create_zip(upload, requested)).repository.name == expected


async def test_a_name_over_the_limit_is_refused(
    service: RepositoryService, settings: Settings
) -> None:
    error = await failure(service.create_zip(FakeUpload(zip_bytes()), "n" * 201))

    assert error.code is ErrorCode.INVALID_REQUEST
    assert error.details == {"field": "name"}
    assert not any((settings.data_dir / "uploads").glob("*"))


async def test_the_same_zip_is_refused_and_not_kept(
    service: RepositoryService, settings: Settings
) -> None:
    first = await service.create_zip(FakeUpload(zip_bytes()), None)

    error = await failure(service.create_zip(FakeUpload(zip_bytes(), "other.zip"), None))

    assert error.code is ErrorCode.DUPLICATE_REPOSITORY
    assert error.details == {"repository_id": str(first.repository.id)}
    assert len(list((settings.data_dir / "uploads").iterdir())) == 1


async def test_a_zip_matching_a_version_being_built_is_refused(
    service: RepositoryService, database: Database
) -> None:
    data = zip_bytes()
    other = await service.create_zip(FakeUpload(zip_bytes([("b.py", b"b")])), None)
    execute(
        database,
        "insert into repository_version (repository_id, status, revision, embedding_model, "
        "embedding_dimensions) values (?, 'staging', ?, 'voyage-code-4', 1024)",
        str(other.repository.id),
        hashlib.sha256(data).hexdigest(),
    )

    error = await failure(service.create_zip(FakeUpload(data), None))

    assert error.details == {"repository_id": str(other.repository.id)}


@pytest.mark.parametrize(
    ("filename", "data", "code"),
    [
        ("notes.txt", zip_bytes(), ErrorCode.INVALID_ARCHIVE),
        ("fake.zip", b"plain text", ErrorCode.INVALID_ARCHIVE),
        ("unsafe.zip", zip_bytes([("../x", b"x")]), ErrorCode.UNSAFE_ARCHIVE),
    ],
)
async def test_a_rejected_upload_leaves_nothing(
    service: RepositoryService,
    settings: Settings,
    database: Database,
    filename: str,
    data: bytes,
    code: ErrorCode,
) -> None:
    error = await failure(service.create_zip(FakeUpload(data, filename), None))

    assert error.code is code
    assert not any((settings.data_dir / "uploads").glob("*"))
    with database.connect() as connection:
        assert connection.execute("select count(*) from repository").fetchone()[0] == 0
        assert connection.execute("select count(*) from ingestion_job").fetchone()[0] == 0


async def test_a_failure_while_receiving_removes_the_partial_file(
    service: RepositoryService, settings: Settings
) -> None:
    class Broken(FakeUpload):
        calls = 0

        async def read(self, size: int = -1) -> bytes:
            self.calls += 1
            if self.calls > 1:
                raise ConnectionResetError("client went away")
            return await super().read(size)

    with pytest.raises(ConnectionResetError):
        await service.create_zip(Broken(zip_bytes()), None)

    assert not any((settings.data_dir / "uploads").glob("*"))


@pytest.mark.parametrize(
    ("job_status", "has_version", "state"),
    [
        ("queued", False, "queued"),
        ("running", False, "indexing"),
        ("failed", False, "failed"),
        ("cancelled", False, "failed"),
        ("succeeded", True, "ready"),
        ("running", True, "ready"),
        ("failed", True, "ready"),
    ],
)
async def test_the_shown_state_follows_the_version_and_job(
    service: RepositoryService,
    database: Database,
    job_status: str,
    has_version: bool,
    state: str,
) -> None:
    created = await service.create_github(URL, None)
    repository_id = str(created.repository.id)
    execute(database, "update ingestion_job set status = ?", job_status)
    if has_version:
        summary = VersionSummaryData(languages={"python": 2}, files_indexed=2)
        execute(
            database,
            "insert into repository_version (id, repository_id, status, revision, "
            "embedding_model, embedding_dimensions, indexed_at, summary) values "
            "(7, ?, 'current', 'abc123', 'voyage-code-4', 1024, '2026-12-01T10:00:00.000000Z', ?)",
            repository_id,
            summary.model_dump_json(),
        )
        execute(database, "update repository set current_version_id = 7")

    found = await service.get(created.repository.id)

    assert found.state == state
    if has_version:
        assert found.current_version is not None
        assert found.current_version.revision == "abc123"
        assert found.current_version.summary.languages == {"python": 2}


async def test_the_latest_job_is_the_newest(service: RepositoryService, database: Database) -> None:
    created = await service.create_github(URL, None)
    execute(database, "update ingestion_job set status = 'failed'")
    execute(
        database,
        "insert into ingestion_job (id, repository_id, kind, status, trace_id, created_at) "
        "values (?, ?, 'reindex', 'queued', 't', '2999-01-01T00:00:00.000000Z')",
        str(uuid4()),
        str(created.repository.id),
    )

    found = await service.get(created.repository.id)

    assert found.latest_job is not None
    assert found.latest_job.kind == "reindex"


async def test_only_one_job_can_be_active_for_a_repository(
    service: RepositoryService, database: Database
) -> None:
    created = await service.create_github(URL, None)

    with pytest.raises(sqlite3.IntegrityError):
        execute(
            database,
            "insert into ingestion_job (id, repository_id, kind, status, trace_id, created_at) "
            "values (?, ?, 'reindex', 'running', 't', '2026-01-01T00:00:00.000000Z')",
            str(uuid4()),
            str(created.repository.id),
        )


async def test_pages_are_newest_first_without_gaps_or_repeats(
    service: RepositoryService, database: Database
) -> None:
    ids: list[UUID] = []
    for number in range(5):
        created = await service.create_github(f"https://github.com/o/r{number}", None)
        ids.append(created.repository.id)
    # Equal times must still page in a stable order.
    execute(
        database,
        "update repository set created_at = '2026-01-01T00:00:00.000000Z' where id in (?, ?)",
        str(ids[1]),
        str(ids[2]),
    )

    seen: list[UUID] = []
    cursor: str | None = None
    for _ in range(5):
        page = await service.list_page(cursor, 2)
        assert len(page.items) <= 2
        seen += [item.repository.id for item in page.items]
        cursor = page.next_cursor
        if cursor is None:
            break

    assert sorted(seen) == sorted(ids)
    assert len(seen) == 5
    assert seen[:3] == [ids[4], ids[3], ids[0]]


@pytest.mark.parametrize("cursor", ["nonsense", "bm90IGEgY3Vyc29y", "W10=", "%%%"])
async def test_a_bad_cursor_is_refused(service: RepositoryService, cursor: str) -> None:
    error = await failure(service.list_page(cursor, 30))

    assert error.code is ErrorCode.INVALID_REQUEST
    assert error.details == {"field": "cursor"}


async def test_an_unknown_repository_is_not_found(service: RepositoryService) -> None:
    assert (await failure(service.get(uuid4()))).code is ErrorCode.NOT_FOUND
