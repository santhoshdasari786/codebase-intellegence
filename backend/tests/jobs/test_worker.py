import asyncio

import pytest

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.storage.database import Database
from helpers import FakeUpload, execute
from jobs.support import GOOD_ZIP, URL, System, build_system


@pytest.fixture
def system(settings: Settings, database: Database) -> System:
    return build_system(settings, database)


async def wait_for(condition: object, seconds: float = 3) -> None:
    async with asyncio.timeout(seconds):
        while not await condition():  # type: ignore[operator]  # an async check
            await asyncio.sleep(0.01)


async def test_there_is_nothing_to_do_without_jobs(system: System) -> None:
    assert not await system.run_next()


async def test_jobs_run_oldest_first_one_at_a_time(system: System) -> None:
    first = await system.service.create_github(f"{URL}1", None)
    second = await system.service.create_github(f"{URL}2", None)
    system.github.hold = asyncio.Event()
    system.worker.start()
    await asyncio.wait_for(system.github.started.wait(), 3)

    assert (await system.state(first.repository.id)).state == "indexing"
    assert (await system.state(second.repository.id)).state == "queued"
    assert system.github.downloads == 1

    system.github.hold.set()

    async def both_ready() -> bool:
        states = [await system.state(item.repository.id) for item in (first, second)]
        return all(item.state == "ready" for item in states)

    await wait_for(both_ready)
    await system.worker.shutdown()


async def test_a_new_job_wakes_the_worker(system: System) -> None:
    system.worker.start()
    await asyncio.sleep(0.05)

    created = await system.service.create_github(URL, None)

    async def ready() -> bool:
        return (await system.state(created.repository.id)).state == "ready"

    await wait_for(ready, 2)
    await system.worker.shutdown()


async def test_the_worker_survives_an_unexpected_error(
    system: System, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    original = system.worker.run_next

    async def flaky() -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("database hiccup")
        return await original()

    monkeypatch.setattr(system.worker, "run_next", flaky)
    monkeypatch.setattr("app.jobs.worker.ERROR_PAUSE_SECONDS", 0.01)
    created = await system.service.create_github(URL, None)
    system.worker.start()

    async def ready() -> bool:
        return (await system.state(created.repository.id)).state == "ready"

    await wait_for(ready)
    await system.worker.shutdown()


async def test_deleting_stops_the_running_job_first(system: System) -> None:
    created = await system.service.create_github(URL, None)
    system.github.hold = asyncio.Event()
    system.worker.start()
    await asyncio.wait_for(system.github.started.wait(), 3)

    await asyncio.wait_for(system.service.delete(created.repository.id), 3)

    for table in ("repository", "ingestion_job", "repository_version", "file"):
        assert system.count(table) == 0
    assert system.files() == []
    # The worker carries on with other work.
    system.github.hold = None
    other = await system.service.create_github(f"{URL}-other", None)

    async def ready() -> bool:
        return (await system.state(other.repository.id)).state == "ready"

    await wait_for(ready)
    await system.worker.shutdown()


async def test_a_queued_job_of_a_deleted_repository_never_runs(system: System) -> None:
    created = await system.service.create_github(URL, None)
    await system.service.delete(created.repository.id)

    assert not await system.run_next()
    assert system.github.downloads == 0


async def test_a_second_job_is_refused_while_one_is_active(system: System) -> None:
    created = await system.service.create_github(URL, None)

    with pytest.raises(AppError) as caught:
        await system.service.reindex_github(created.repository.id)

    assert caught.value.code is ErrorCode.JOB_IN_PROGRESS


async def test_recovery_fails_interrupted_jobs_and_removes_their_data(
    system: System,
) -> None:
    created = await system.service.create_github(URL, None)
    job = created.latest_job
    assert job is not None
    execute(
        system.database,
        "insert into repository_version (id, repository_id, status, revision, "
        "embedding_model, embedding_dimensions) values (9, ?, 'staging', 'r', 'm', 1024)",
        str(created.repository.id),
    )
    execute(
        system.database,
        "update ingestion_job set status = 'running', stage = 'discovering', version_id = 9",
    )

    await system.worker.recover()

    found = await system.state(created.repository.id)
    assert found.state == "failed"
    assert found.latest_job is not None
    assert found.latest_job.status == "failed"
    assert found.latest_job.stage == "discovering"
    assert found.latest_job.error_code == "indexing_interrupted"
    assert found.latest_job.finished_at is not None
    assert system.count("repository_version") == 0


async def test_recovery_keeps_queued_jobs(system: System) -> None:
    created = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)

    await system.worker.recover()
    await system.run_next()

    assert (await system.state(created.repository.id)).state == "ready"


async def test_recovery_finishes_requested_deletions(system: System) -> None:
    await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    execute(system.database, "update repository set delete_requested_at = created_at")

    await system.worker.recover()

    assert system.count("repository") == 0
    assert system.files() == []
