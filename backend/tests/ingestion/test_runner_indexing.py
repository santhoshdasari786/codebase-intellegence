import asyncio

import pytest

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.storage.database import Database
from archives import zip_bytes
from fakes import FakeEmbedder
from fixtures.code import fastapi_app
from helpers import FakeUpload
from jobs.support import URL, System, build_system

SEARCH_TABLES = ("chunk", "chunk_vector", "chunk_fts")


@pytest.fixture
def system(settings: Settings, database: Database) -> System:
    built = build_system(settings, database)
    built.github.archive = zip_bytes(
        [(path, text.encode()) for path, text in fastapi_app.FILES.items()]
    )
    return built


def one(system: System, query: str) -> int:
    with system.database.connect() as connection:
        return connection.execute(query).fetchone()[0]


async def test_every_piece_is_stored_embedded_and_searchable(system: System) -> None:
    created = await system.service.create_github(URL, None)

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.state == "ready"
    chunks = system.count("chunk")
    assert chunks > 10
    assert system.count("chunk_vector") == chunks
    assert system.count("chunk_fts") == chunks
    assert sum(len(batch) for batch in system.embedder.batches) == chunks
    assert all(text.startswith("File: ") for batch in system.embedder.batches for text in batch)
    assert found.latest_job is not None
    assert found.latest_job.progress_done == found.latest_job.progress_total
    assert found.current_version is not None
    assert found.current_version.summary.suggested_questions
    assert found.current_version.embedding_model == "voyage-code-4"


async def test_pieces_match_their_source_lines(system: System) -> None:
    await system.service.create_github(URL, None)
    await system.run_next()

    with system.database.connect() as connection:
        rows = connection.execute(
            "select chunk.content, chunk.line_start, chunk.line_end, file.content as source, "
            "chunk.symbol_id, chunk.symbol_kind, symbol.kind, symbol.file_id = chunk.file_id "
            "from chunk join file on file.id = chunk.file_id "
            "left join symbol on symbol.id = chunk.symbol_id"
        ).fetchall()
    for row in rows:
        lines = row["source"].split("\n")
        assert row["content"] == "\n".join(lines[row["line_start"] - 1 : row["line_end"]])
        if row["symbol_id"] is not None:
            assert row["symbol_kind"] == row["kind"]
            assert row[7] == 1


async def test_secrets_never_reach_the_embedding_service(system: System) -> None:
    secret = "ghp_" + "Zz9" * 13
    system.github.archive = zip_bytes([("a.py", f'TOKEN = "{secret}"\n'.encode())])
    await system.service.create_github(URL, None)

    await system.run_next()

    sent = "".join(text for batch in system.embedder.batches for text in batch)
    assert "[REDACTED]" in sent
    assert secret not in sent


@pytest.mark.parametrize("code", [ErrorCode.SEARCH_SERVICE_UNAVAILABLE, ErrorCode.NOT_CONFIGURED])
async def test_a_search_service_failure_fails_the_job_safely(
    system: System, code: ErrorCode
) -> None:
    system.embedder.error = AppError(code)
    created = await system.service.create_github(URL, None)

    await system.run_next()

    found = await system.state(created.repository.id)
    assert found.state == "failed"
    assert found.latest_job is not None
    assert (found.latest_job.stage, found.latest_job.error_code) == ("embedding", code.value)
    for table in (*SEARCH_TABLES, "file", "symbol", "repository_version"):
        assert system.count(table) == 0


async def test_a_failed_reindex_keeps_the_old_search_data(system: System) -> None:
    created = await system.service.create_github(URL, None)
    await system.run_next()
    before = system.count("chunk")
    system.embedder.error = AppError(ErrorCode.SEARCH_SERVICE_UNAVAILABLE)
    await system.service.reindex_github(created.repository.id)

    await system.run_next()

    for table in SEARCH_TABLES:
        assert system.count(table) == before
    assert (await system.state(created.repository.id)).state == "ready"


async def test_the_new_version_is_invisible_until_published(system: System) -> None:
    created = await system.service.create_github(URL, None)
    await system.run_next()
    current = one(system, "select current_version_id from repository")
    system.embedder.hold = asyncio.Event()
    system.embedder.started.clear()
    await system.service.reindex_github(created.repository.id)
    running = asyncio.create_task(system.run_next())
    await asyncio.wait_for(system.embedder.started.wait(), 3)

    assert one(system, "select current_version_id from repository") == current
    assert one(system, "select count(distinct version_id) from chunk") == 2

    system.embedder.hold.set()
    await asyncio.wait_for(running, 3)

    assert one(system, "select current_version_id from repository") != current
    assert one(system, "select count(distinct version_id) from chunk") == 1
    assert system.count("chunk_vector") == system.count("chunk")


async def test_stopping_during_embedding_leaves_nothing(system: System) -> None:
    created = await system.service.create_github(URL, None)
    system.embedder.hold = asyncio.Event()
    system.worker.start()
    await asyncio.wait_for(system.embedder.started.wait(), 3)

    await asyncio.wait_for(system.service.delete(created.repository.id), 3)

    for table in (*SEARCH_TABLES, "file", "repository"):
        assert system.count(table) == 0
    await system.worker.shutdown()


async def test_a_repository_of_blank_files_is_ready_without_pieces(system: System) -> None:
    system.github.archive = zip_bytes([("empty.py", b""), ("blank.txt", b"\n\n")])
    created = await system.service.create_github(URL, None)

    await system.run_next()

    assert (await system.state(created.repository.id)).state == "ready"
    assert system.count("chunk") == 0
    assert system.embedder.batches == []


async def test_a_new_model_is_recorded_when_indexed_again(
    system: System, settings: Settings, database: Database
) -> None:
    created = await system.service.create_zip(
        FakeUpload(zip_bytes([("a.py", b"def f(): pass\n")])), None
    )
    await system.run_next()
    changed = build_system(settings.model_copy(update={"embedding_model": "voyage-4"}), database)
    assert isinstance(changed.embedder, FakeEmbedder)
    before = await changed.state(created.repository.id)
    assert before.current_version is not None
    assert before.current_version.embedding_model == "voyage-code-4"

    await changed.service.reindex_zip(
        created.repository.id, FakeUpload(zip_bytes([("a.py", b"def g(): pass\n")]))
    )
    await changed.run_next()

    after = await changed.state(created.repository.id)
    assert after.current_version is not None
    assert after.current_version.embedding_model == "voyage-4"


async def test_deleting_leaves_no_search_rows(system: System) -> None:
    created = await system.service.create_github(URL, None)
    await system.run_next()

    await system.service.delete(created.repository.id)

    for table in SEARCH_TABLES:
        assert system.count(table) == 0


async def test_deleted_code_does_not_linger_in_the_database_files(system: System) -> None:
    marker = "UnmistakableMarkerName"
    system.github.archive = zip_bytes(
        [("a.py", f"def {marker}():\n    return '{marker}'\n".encode())]
    )
    kept = await system.service.create_zip(
        FakeUpload(zip_bytes([("keep.py", b"def staying(): pass\n")])), None
    )
    created = await system.service.create_github(URL, None)
    await system.run_next()
    await system.run_next()

    def stored() -> bytes:
        folder = system.settings.data_dir
        return b"".join(path.read_bytes() for path in folder.glob("app.db*")).lower()

    assert marker.lower().encode() in stored()

    await system.service.delete(created.repository.id)

    assert marker.lower().encode() not in stored()
    assert b"unmist" not in stored()
    assert (await system.state(kept.repository.id)).state == "ready"
