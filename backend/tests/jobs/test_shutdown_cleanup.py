import asyncio
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.factory import create_app
from app.storage.database import Database
from helpers import FakeUpload
from jobs.support import GOOD_ZIP, URL, System, build_system


@pytest.fixture
def system(settings: Settings, database: Database) -> System:
    return build_system(settings, database)


@pytest.mark.parametrize("archive", [GOOD_ZIP, b"PK\x03\x04broken"], ids=["success", "failure"])
async def test_temporary_files_go_when_a_job_ends(system: System, archive: bytes) -> None:
    system.github.archive = archive
    await system.service.create_github(URL, None)

    await system.run_next()

    assert system.files() == []


async def test_a_failed_zip_job_removes_the_upload(system: System) -> None:
    await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    upload = next((system.settings.data_dir / "uploads").iterdir())
    upload.write_bytes(b"damaged after it was accepted")

    await system.run_next()

    assert system.files() == []


async def test_startup_removes_leftovers_but_keeps_queued_uploads(system: System) -> None:
    queued = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    assert queued.latest_job is not None
    data = system.settings.data_dir
    (data / "uploads" / "orphan.zip").write_bytes(b"x")
    (data / "uploads" / "half.zip.part").write_bytes(b"x")
    (data / "work" / str(queued.latest_job.id) / "files").mkdir(parents=True)
    (data / "work" / "other").mkdir()

    await system.worker.recover()

    assert system.files() == [f"uploads/{queued.latest_job.id}.zip"]


async def test_shutdown_marks_the_running_job_interrupted(system: System) -> None:
    created = await system.service.create_github(URL, None)
    system.github.hold = asyncio.Event()
    system.worker.start()
    await asyncio.wait_for(system.github.started.wait(), 3)

    await asyncio.wait_for(system.worker.shutdown(), 3)

    found = await system.state(created.repository.id)
    assert found.latest_job is not None
    assert found.latest_job.status == "failed"
    assert found.latest_job.error_code == "indexing_interrupted"
    assert found.latest_job.stage == "fetching"
    assert system.count("repository_version") == 0
    assert system.files() == []


async def test_shutdown_starts_no_further_job(system: System) -> None:
    await system.service.create_github(f"{URL}1", None)
    await system.service.create_github(f"{URL}2", None)
    system.github.hold = asyncio.Event()
    system.worker.start()
    await asyncio.wait_for(system.github.started.wait(), 3)

    await system.worker.shutdown()

    assert system.github.downloads == 1
    with system.database.connect() as connection:
        queued = "select count(*) from ingestion_job where status = 'queued'"
        assert connection.execute(queued).fetchone()[0] == 1


async def test_shutting_down_an_idle_or_unstarted_worker_is_safe(system: System) -> None:
    await system.worker.shutdown()
    system.worker.start()
    await system.worker.shutdown()


def test_the_application_stops_the_worker_then_closes_the_database(
    make_settings: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    order: list[str] = []

    async def shutdown(_: object) -> None:
        order.append("worker")

    monkeypatch.setattr("app.jobs.worker.JobWorker.shutdown", shutdown)

    def close(_: Database) -> None:
        order.append("database")

    monkeypatch.setattr(Database, "close", close)

    with TestClient(create_app(make_settings()), base_url="http://localhost"):
        pass

    assert order == ["worker", "database"]
