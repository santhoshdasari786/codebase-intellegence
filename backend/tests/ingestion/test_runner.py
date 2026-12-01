import json
from typing import Any

import pytest

from app.core.errors import AppError, ErrorCode
from app.core.logging import configure_logging
from app.core.settings import Settings
from app.ingestion.runner import IngestionRunner
from app.repositories.models import Stage
from app.storage.database import Database
from archives import symlink_zip, zip_bytes
from fixtures.code import fastapi_app
from fixtures.repositories import FILES, INDEXED, PLANTED, SKIPPED
from helpers import FakeUpload
from jobs.support import GOOD_ZIP, URL, System, build_system

STAGES = [
    "fetching",
    "extracting",
    "discovering",
    "analysing",
    "chunking",
    "embedding",
    "publishing",
]


@pytest.fixture
def system(settings: Settings, database: Database) -> System:
    return build_system(settings, database)


@pytest.fixture
def stages(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    original = IngestionRunner.enter_stage

    async def record(self: IngestionRunner, job: Any, stage: Any, total: int = 0) -> None:
        seen.append(stage)
        await original(self, job, stage, total)

    monkeypatch.setattr(IngestionRunner, "enter_stage", record)
    return seen


async def test_a_github_repository_becomes_ready(system: System, stages: list[str]) -> None:
    created = await system.service.create_github(URL, None)

    assert await system.run_next()

    found = await system.state(created.repository.id)
    assert stages == STAGES
    assert found.state == "ready"
    assert found.current_version is not None
    assert found.current_version.revision == "c" * 40
    assert found.current_version.indexed_at is not None
    assert found.current_version.embedding_model == "voyage-code-4"
    assert found.current_version.embedding_dimensions == 1024
    summary = found.current_version.summary
    assert summary.files_indexed == 2
    assert summary.languages == {"python": 1, "md": 1}
    assert summary.skipped == {}
    job = found.latest_job
    assert job is not None
    assert (job.status, job.stage) == ("succeeded", "publishing")
    assert job.started_at is not None
    assert job.finished_at is not None
    assert job.error_code is None
    assert system.files() == []


async def test_a_zip_repository_stores_the_expected_files(system: System) -> None:
    archive = zip_bytes([(f"demo/{path}", content) for path, content in FILES.items()])
    created = await system.service.create_zip(FakeUpload(archive), None)

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.current_version is not None
    summary = found.current_version.summary
    assert summary.files_indexed == len(INDEXED)
    assert sum(summary.skipped.values()) == len(SKIPPED)
    assert summary.redactions >= 8
    assert found.current_version.revision == found.repository.source_key
    assert system.github.downloads == 0
    assert system.files() == []
    with system.database.connect() as connection:
        rows = connection.execute("select path, status, content, size_bytes from file").fetchall()
    assert {row["path"] for row in rows if row["status"] == "indexed"} == set(INDEXED)
    everything = "".join(row["content"] or "" for row in rows)
    assert [secret for secret in PLANTED if secret in everything] == []


async def test_links_are_reported(system: System) -> None:
    archive = zip_bytes([("a.py", b"x")])
    linked = symlink_zip("link", "a.py")
    merged = _merge(archive, linked)
    created = await system.service.create_zip(FakeUpload(merged), None)

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.current_version is not None
    assert found.current_version.summary.skipped == {"link": 1}


def _merge(first: bytes, second: bytes) -> bytes:
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as target:
        for data in (first, second):
            with zipfile.ZipFile(io.BytesIO(data)) as source:
                for info in source.infolist():
                    target.writestr(info, source.read(info))
    return buffer.getvalue()


async def test_progress_counts_files(system: System, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[int, int]] = []
    original = IngestionRunner.report_progress

    async def record(self: IngestionRunner, job: Any, done: int, total: int) -> None:
        seen.append((done, total))
        await original(self, job, done, total)

    monkeypatch.setattr(IngestionRunner, "report_progress", record)
    await system.service.create_github(URL, None)

    await system.run_next()

    assert seen[-1] == (2, 2)
    assert all(done <= total for done, total in seen)


@pytest.mark.parametrize(
    ("method", "stage"),
    [
        ("fetch", "fetching"),
        ("extract", "extracting"),
        ("discover_files", "discovering"),
        ("analyse", "analysing"),
        ("chunk", "chunking"),
        ("embed", "embedding"),
        ("publish", "publishing"),
    ],
)
@pytest.mark.parametrize(
    ("error", "code"),
    [
        (AppError(ErrorCode.SOURCE_FETCH_FAILED, "Could not fetch."), "source_fetch_failed"),
        (RuntimeError("secret internal detail"), "indexing_failed"),
    ],
    ids=["known", "unexpected"],
)
async def test_a_failure_in_any_stage_leaves_no_partial_data(
    system: System,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    stage: Stage,
    error: Exception,
    code: str,
) -> None:
    original = getattr(IngestionRunner, method)

    async def fail(self: IngestionRunner, *args: Any) -> Any:
        await self.enter_stage(args[0], stage)  # as the real stage does first
        raise error

    assert original
    monkeypatch.setattr(IngestionRunner, method, fail)
    created = await system.service.create_github(URL, None)

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.state == "failed"
    job = found.latest_job
    assert job is not None
    assert (job.status, job.stage, job.error_code) == ("failed", stage, code)
    assert job.finished_at is not None
    assert "secret internal detail" not in (job.error_message or "")
    assert system.count("repository_version") == 0
    assert system.count("file") == 0
    assert system.files() == []


async def test_an_error_keeps_its_details(system: System) -> None:
    system.github.archive = zip_bytes([(".env", b"A=1")])
    created = await system.service.create_github(URL, None)

    await system.run_next()

    job = (await system.state(created.repository.id)).latest_job
    assert job is not None
    assert job.error_code == "no_indexable_files"
    assert job.error_details == {"secret_file": 1}


async def test_an_unsafe_download_is_rejected(system: System) -> None:
    system.github.archive = zip_bytes([("../x", b"x")])
    created = await system.service.create_github(URL, None)

    await system.run_next()

    job = (await system.state(created.repository.id)).latest_job
    assert job is not None
    assert job.error_code == "unsafe_archive"
    assert system.files() == []


async def test_a_missing_upload_fails_clearly(system: System) -> None:
    created = await system.service.create_zip(FakeUpload(GOOD_ZIP), None)
    for upload in (system.settings.data_dir / "uploads").iterdir():
        upload.unlink()

    await system.run_next()

    job = (await system.state(created.repository.id)).latest_job
    assert job is not None
    assert job.error_code == "indexing_failed"
    assert "upload" in (job.error_message or "").lower()


async def test_logs_follow_the_job_and_hold_no_content(
    system: System, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging("INFO")
    system.github.archive = zip_bytes([("a.py", b"unmistakable_file_content = 1\n")])
    created = await system.service.create_github(URL, None)

    await system.run_next()

    output = capsys.readouterr().out
    lines = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    assert created.latest_job is not None
    job_lines = [line for line in lines if line["event"].startswith("job.")]
    assert [line["stage"] for line in job_lines if line["event"] == "job.stage"] == STAGES
    assert job_lines[-1]["event"] == "job.finished"
    assert job_lines[-1]["status"] == "succeeded"
    assert {line["trace_id"] for line in job_lines} == {created.latest_job.trace_id}
    assert "unmistakable_file_content" not in output


async def test_analysis_is_stored_and_counted(system: System) -> None:
    files = fastapi_app.FILES | {"app/broken.py": "def ok(): pass\n\nclass Broken(:\n"}
    system.github.archive = zip_bytes([(path, text.encode()) for path, text in files.items()])
    created = await system.service.create_github(URL, None)

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.current_version is not None
    summary = found.current_version.summary
    assert summary.endpoints == len(fastapi_app.ENDPOINTS)
    assert summary.dependencies == len(fastapi_app.DEPENDENCIES)
    assert summary.symbols == system.count("symbol") > 10
    assert summary.parse_problems == 1
    assert system.count("endpoint") == summary.endpoints
    assert system.count("dependency") == summary.dependencies
    with system.database.connect() as connection:
        statuses = dict(connection.execute("select path, parse_status from file").fetchall())
        kinds = {
            row[0] for row in connection.execute("select distinct resolution from import_edge")
        }
        wrong_lines = connection.execute(
            "select count(*) from symbol join file on file.id = symbol.file_id "
            "where line_end > line_count"
        ).fetchone()[0]
        orphans = connection.execute(
            "select count(*) from symbol child join symbol parent on parent.id = child.parent_id "
            "where parent.file_id != child.file_id"
        ).fetchone()[0]
    assert statuses["app/broken.py"] == "partial"
    assert statuses["app/main.py"] == "parsed"
    assert statuses["pyproject.toml"] == "parsed"
    assert kinds == {"file", "package", "stdlib", "unresolved"}
    assert (wrong_lines, orphans) == (0, 0)


async def test_a_file_that_crashes_analysis_does_not_stop_indexing(
    system: System, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(path: str, content: str) -> None:
        raise RuntimeError(content)

    monkeypatch.setattr("app.analysis.repository.parse_source", crash)
    created = await system.service.create_github(URL, None)

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.state == "ready"
    assert found.current_version is not None
    assert found.current_version.summary.parse_problems == 1


async def test_a_new_version_replaces_the_analysis(system: System) -> None:
    system.github.archive = zip_bytes([("a.py", b"def first(): pass\n")])
    created = await system.service.create_github(URL, None)
    await system.run_next()
    system.github.archive = zip_bytes([("b.py", b"def second(): pass\n")])
    await system.service.reindex_github(created.repository.id)

    await system.run_next()

    with system.database.connect() as connection:
        names = {row[0] for row in connection.execute("select name from symbol")}
    assert names == {"b", "second"}


async def test_deleting_removes_the_analysis(system: System) -> None:
    system.github.archive = zip_bytes(
        [(path, text.encode()) for path, text in fastapi_app.FILES.items()]
    )
    created = await system.service.create_github(URL, None)
    await system.run_next()

    await system.service.delete(created.repository.id)

    for table in ("symbol", "endpoint", "dependency", "import_edge", "file"):
        assert system.count(table) == 0
