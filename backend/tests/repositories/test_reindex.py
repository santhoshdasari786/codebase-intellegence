import pytest

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.storage.database import Database
from archives import zip_bytes
from helpers import FakeUpload
from jobs.support import GOOD_ZIP, URL, System, build_system

NEW_ZIP = zip_bytes([("repo/changed.py", b"y = 2\n")])


@pytest.fixture
def system(settings: Settings, database: Database) -> System:
    return build_system(settings, database)


async def failure(awaitable: object) -> AppError:
    with pytest.raises(AppError) as caught:
        await awaitable  # type: ignore[misc]  # any awaitable from the service
    return caught.value


def paths(system: System) -> list[str]:
    with system.database.connect() as connection:
        return sorted(row[0] for row in connection.execute("select path from file"))


async def test_a_github_reindex_replaces_the_version(system: System) -> None:
    created = await system.service.create_github(URL, None)
    await system.run_next()
    system.github.archive, system.github.commit = NEW_ZIP, "d" * 40

    queued = await system.service.reindex_github(created.repository.id)

    # The old version stays in use while the new one is built.
    assert queued.state == "ready"
    assert queued.latest_job is not None
    assert queued.latest_job.kind == "reindex"
    assert paths(system) == ["README.md", "app/main.py"]

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.current_version is not None
    assert found.current_version.revision == "d" * 40
    assert paths(system) == ["changed.py"]
    assert system.count("repository_version") == 1


async def test_a_failed_reindex_keeps_the_old_version(system: System) -> None:
    created = await system.service.create_github(URL, None)
    await system.run_next()
    system.github.archive = b"PK\x03\x04broken"
    await system.service.reindex_github(created.repository.id)

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.state == "ready"
    assert found.current_version is not None
    assert found.current_version.revision == "c" * 40
    assert found.latest_job is not None
    assert found.latest_job.status == "failed"
    assert paths(system) == ["README.md", "app/main.py"]
    assert system.count("repository_version") == 1


async def test_a_failed_first_run_can_be_retried(system: System) -> None:
    created = await system.service.create_github(URL, None)
    system.github.archive = b"PK\x03\x04broken"
    await system.run_next()
    system.github.archive = GOOD_ZIP

    queued = await system.service.reindex_github(created.repository.id)
    assert queued.state == "queued"
    await system.run_next()

    assert (await system.state(created.repository.id)).state == "ready"


async def test_github_is_checked_before_a_retry_is_queued(system: System) -> None:
    created = await system.service.create_github(URL, None)
    await system.run_next()
    system.github.resolve_error = AppError(ErrorCode.SOURCE_RATE_LIMITED)

    error = await failure(system.service.reindex_github(created.repository.id))

    assert error.code is ErrorCode.SOURCE_RATE_LIMITED
    assert system.count("ingestion_job") == 1


async def test_a_zip_reindex_takes_the_new_files_identity(system: System) -> None:
    created = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    await system.run_next()
    old_key = (await system.state(created.repository.id)).repository.source_key

    queued = await system.service.reindex_zip(created.repository.id, FakeUpload(NEW_ZIP))

    assert queued.repository.source_key == old_key
    await system.run_next()
    found = await system.state(created.repository.id)
    assert found.repository.source_key != old_key
    assert found.current_version is not None
    assert found.repository.source_key == found.current_version.revision
    assert found.repository.name == created.repository.name
    assert paths(system) == ["changed.py"]
    assert system.files() == []
    # The old file identifies nothing now.
    await system.service.create_zip(FakeUpload(GOOD_ZIP), None)


async def test_the_same_zip_can_be_indexed_again(system: System) -> None:
    created = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    await system.run_next()

    await system.service.reindex_zip(created.repository.id, FakeUpload(GOOD_ZIP))
    await system.run_next()

    assert (await system.state(created.repository.id)).state == "ready"


async def test_another_repositorys_zip_is_refused_and_not_kept(system: System) -> None:
    first = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    await system.run_next()
    second = await system.service.create_zip(FakeUpload(NEW_ZIP), None)
    await system.run_next()

    error = await failure(system.service.reindex_zip(first.repository.id, FakeUpload(NEW_ZIP)))

    assert error.code is ErrorCode.DUPLICATE_REPOSITORY
    assert error.details == {"repository_id": str(second.repository.id)}
    assert system.files() == []
    assert system.count("ingestion_job") == 2


async def test_a_new_file_taken_by_another_repository_meanwhile_fails_cleanly(
    system: System,
) -> None:
    first = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    await system.run_next()
    await system.service.reindex_zip(first.repository.id, FakeUpload(NEW_ZIP))
    await system.service.create_zip(FakeUpload(NEW_ZIP), None)

    await system.run_next()

    found = await system.state(first.repository.id)
    assert found.latest_job is not None
    assert found.latest_job.error_code == "duplicate_repository"
    assert paths(system) == ["README.md", "app/main.py"]


@pytest.mark.parametrize(
    ("data", "code"),
    [(b"text", ErrorCode.INVALID_ARCHIVE), (zip_bytes([("../x", b"x")]), ErrorCode.UNSAFE_ARCHIVE)],
)
async def test_a_rejected_reindex_upload_changes_nothing(
    system: System, data: bytes, code: ErrorCode
) -> None:
    created = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    await system.run_next()

    error = await failure(system.service.reindex_zip(created.repository.id, FakeUpload(data)))

    assert error.code is code
    assert system.files() == []
    assert system.count("ingestion_job") == 1


async def test_each_kind_has_its_own_reindex(system: System) -> None:
    zipped = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    linked = await system.service.create_github(URL, None)
    await system.run_next()
    await system.run_next()

    for attempt in (
        system.service.reindex_github(zipped.repository.id),
        system.service.reindex_zip(linked.repository.id, FakeUpload(NEW_ZIP)),
    ):
        assert (await failure(attempt)).code is ErrorCode.INVALID_REQUEST


async def test_a_zip_reindex_is_refused_while_a_job_is_active(system: System) -> None:
    created = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)

    error = await failure(system.service.reindex_zip(created.repository.id, FakeUpload(NEW_ZIP)))

    assert error.code is ErrorCode.JOB_IN_PROGRESS
    assert len(system.files()) == 1
