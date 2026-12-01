"""Chats, stale citations, the answer trace and cost."""

from collections.abc import Callable
from decimal import Decimal
from uuid import uuid4

import pytest

from answering.support import Chat, answer_of, chat
from app.conversations.models import UsageRecord
from app.conversations.service import DEFAULT_TITLE, title_from
from app.conversations.trace import estimate_cost
from app.core.errors import AppError, ErrorCode
from app.core.settings import ModelPrice, Settings
from app.storage.database import Database
from archives import zip_bytes
from helpers import FakeUpload


@pytest.fixture
async def built(settings: Settings, database: Database) -> Chat:
    return await chat(settings, database)


async def test_the_first_question_names_the_conversation(built: Chat) -> None:
    assert (await built.conversations.get(built.conversation)).title == DEFAULT_TITLE

    await built.run("Where is\n`verify_password`?")
    await built.run("And who calls it?")

    assert (await built.conversations.get(built.conversation)).title == (
        "Where is `verify_password`?"
    )


async def test_a_chosen_title_is_kept(built: Chat) -> None:
    named = await built.conversations.create(built.search.repository, "Security review")

    stream = await built.ask(conversation=named.id)
    [event async for event in stream.events()]

    assert (await built.conversations.get(named.id)).title == "Security review"


def test_long_titles_are_shortened() -> None:
    assert len(title_from("word " * 100)) == 80
    assert title_from("word " * 100).endswith("…")


async def test_rename(built: Chat) -> None:
    renamed = await built.conversations.rename(built.conversation, "Login")

    assert renamed.title == "Login"
    with pytest.raises(AppError) as raised:
        await built.conversations.rename(uuid4(), "x")
    assert raised.value.code == ErrorCode.NOT_FOUND


async def test_the_most_recently_used_come_first_in_pages(built: Chat) -> None:
    for number in range(4):
        await built.conversations.create(built.search.repository, f"chat {number}")
    await built.run()

    first = await built.conversations.list_page(built.search.repository, None, 3)
    second = await built.conversations.list_page(built.search.repository, first.next_cursor, 3)

    titles = [c.title for c in first.items + second.items]
    assert titles[1:] == ["chat 3", "chat 2", "chat 1", "chat 0"]
    assert first.items[0].id == built.conversation
    assert second.next_cursor is None


async def test_messages_page_newest_first(built: Chat) -> None:
    for number in range(3):
        await built.run(f"Question {number} about `verify_password`?")

    first = await built.conversations.messages(built.conversation, None, 4)
    second = await built.conversations.messages(built.conversation, first.next_cursor, 4)

    assert [m.sequence for m in first.items] == [5, 4, 3, 2]
    assert [m.sequence for m in second.items] == [1, 0]
    assert second.next_cursor is None


async def test_history_survives_a_restart(built: Chat, settings: Settings) -> None:
    await built.run()
    before = await built.messages()

    reopened = Database(settings.data_dir / "app.db")
    try:
        from app.conversations.service import ConversationService

        service = ConversationService(reopened, built.questions)
        after = (await service.messages(built.conversation, None, 30)).items[::-1]
    finally:
        reopened.close()

    assert after == before


async def test_delete_removes_everything(built: Chat) -> None:
    await built.run()

    await built.conversations.delete(built.conversation)

    for table in ("conversation", "message", "citation", "answer_trace"):
        assert built.search.system.count(table) == 0
    with pytest.raises(AppError):
        await built.conversations.get(built.conversation)


async def test_a_reindex_marks_citations_stale(built: Chat) -> None:
    await built.run()
    before = (await built.messages())[-1].citations[0]
    upload = FakeUpload(zip_bytes([("app/new.py", b"y = 2\n")]))
    await built.search.system.service.reindex_zip(built.search.repository, upload)
    await built.search.system.run_next()

    after = (await built.messages())[-1].citations[0]

    assert after.stale
    assert after.file_id is None
    assert after.excerpt == before.excerpt
    assert (after.file_path, after.line_start) == (before.file_path, before.line_start)


async def test_conversations_need_a_ready_repository(built: Chat) -> None:
    created = await built.search.system.service.create_github("https://github.com/owner/repo", None)

    with pytest.raises(AppError) as raised:
        await built.conversations.create(created.repository.id, None)
    assert raised.value.code == ErrorCode.REPOSITORY_NOT_READY
    with pytest.raises(AppError) as missing:
        await built.conversations.create(uuid4(), None)
    assert missing.value.code == ErrorCode.NOT_FOUND


async def test_the_trace_explains_the_answer(built: Chat, settings: Settings) -> None:
    await built.run()
    answer = answer_of(await built.run("What calls it?"))

    trace = await built.conversations.trace(built.conversation, answer.id)

    assert [call.service for call in trace.usage] == [
        "rewrite",
        "embedding",
        "rerank",
        "answer",
    ]
    assert trace.estimated_cost_usd == estimate_cost(trace.usage, settings.price_table)
    assert trace.estimated_cost_usd is not None
    assert trace.estimated_cost_usd > 0
    assert trace.citation_check is not None
    assert trace.citation_check.kept == 1
    assert any(candidate.used for candidate in trace.candidates)
    assert {"understanding", "retrieving", "generating", "first_text", "total"} <= set(
        trace.timings_ms
    )
    saved = trace.model_dump_json()
    assert "untrusted" not in saved
    assert "hashlib.scrypt" not in saved


async def test_traces_belong_to_their_conversation(built: Chat) -> None:
    answer = answer_of(await built.run())
    other = await built.conversations.create(built.search.repository, None)

    with pytest.raises(AppError) as raised:
        await built.conversations.trace(other.id, answer.id)

    assert raised.value.code == ErrorCode.NOT_FOUND


def usage(model: str, tokens: int, output: int = 0) -> UsageRecord:
    return UsageRecord(service="answer", model=model, input_tokens=tokens, output_tokens=output)


def test_cost_is_tokens_times_price() -> None:
    prices = {
        "a": ModelPrice(input=Decimal("4"), output=Decimal("20")),
        "b": ModelPrice(input=Decimal("0.12")),
    }

    cost = estimate_cost([usage("a", 1_000, 100), usage("b", 500)], prices)

    assert cost == Decimal("0.006060")
    assert estimate_cost([], prices) == 0
    assert estimate_cost([usage("a", 1), usage("unknown", 1)], prices) is None
    assert estimate_cost([usage("b", 1, 1)], prices) is None


async def test_a_missing_price_shows_usage_only(
    make_settings: Callable[..., Settings], database: Database
) -> None:
    built = await chat(make_settings(price_table={}), database)

    answer = answer_of(await built.run())
    trace = await built.conversations.trace(built.conversation, answer.id)

    assert trace.estimated_cost_usd is None
    assert trace.usage
