from datetime import UTC, datetime

from answering.support import chat
from app.core.settings import Settings
from app.jobs.recovery import recover
from app.storage.database import Database
from app.storage.repositories import format_time
from helpers import execute


async def test_waiting_questions_become_stopped(settings: Settings, database: Database) -> None:
    built = await chat(settings, database)
    await built.run()
    execute(database, "update message set status = 'pending' where sequence = 0")

    await recover(database, settings)

    assert [m.status for m in await built.messages()] == ["stopped", "done"]


async def test_requested_deletions_finish_with_their_chats(
    settings: Settings, database: Database
) -> None:
    built = await chat(settings, database)
    await built.run()
    execute(
        database,
        "update repository set delete_requested_at = ?",
        format_time(datetime.now(UTC)),
    )

    await recover(database, settings)

    for table in ("repository", "conversation", "message", "citation", "answer_trace"):
        assert built.search.system.count(table) == 0
