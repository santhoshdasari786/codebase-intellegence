"""The question pipeline from saved question to saved answer."""

import asyncio
from collections.abc import Callable
from uuid import uuid4

import pytest

from answering.support import ANSWER, QUESTION, Chat, answer_of, chat, error_of
from app.answering.citations import NOT_ENOUGH_TEXT
from app.answering.prompts import PROMPT_VERSION
from app.answering.service import Delta, Result, StageChanged, Started
from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.providers.llm import Completed, TextDelta, Usage
from app.storage.database import Database
from archives import zip_bytes
from helpers import FakeUpload


@pytest.fixture
async def built(settings: Settings, database: Database) -> Chat:
    return await chat(settings, database)


def holding(built: Chat) -> None:
    """The model writes its first text and then waits."""

    built.model.hold = asyncio.Event()


async def test_an_answer_goes_through_every_stage(built: Chat) -> None:
    events = await built.run()

    assert isinstance(events[0], Started)
    assert events[0].trace_id == "trace-1"
    assert [e.stage for e in events if isinstance(e, StageChanged)] == [
        "understanding",
        "retrieving",
        "generating",
        "checking",
    ]
    assert [e.text for e in events if isinstance(e, Delta)] == [ANSWER]
    assert sum(isinstance(e, Result) for e in events) == 1
    answer = answer_of(events)
    assert answer.outcome == "answered"
    assert answer.content == ANSWER
    assert answer.model == "claude-opus-5-5"
    assert answer.prompt_version == PROMPT_VERSION
    assert answer.closest_files == []
    citation = answer.citations[0]
    assert citation.file_id is not None
    assert not citation.stale


async def test_question_and_answer_are_saved(built: Chat) -> None:
    await built.run()

    question, answer = await built.messages()

    assert (question.role, question.status, question.content) == ("user", "done", QUESTION)
    assert (answer.role, answer.status, answer.sequence) == ("assistant", "done", 1)
    assert question.trace_id == answer.trace_id == "trace-1"


async def test_weak_evidence_skips_the_model(
    make_settings: Callable[..., Settings], database: Database
) -> None:
    built = await chat(make_settings(evidence_min_score=2.0), database)

    events = await built.run("How are rockets steered?")

    assert built.model.requests == []
    answer = answer_of(events)
    assert answer.outcome == "not_enough_evidence"
    assert answer.content == NOT_ENOUGH_TEXT
    assert answer.model is None
    assert "use_exact_name" in answer.tips
    assert answer.closest_files
    trace = await built.conversations.trace(built.conversation, answer.id)
    assert trace.citation_check is None
    assert {call.service for call in trace.usage} == {"embedding", "rerank"}


async def test_the_models_own_decline_is_not_shown(built: Chat) -> None:
    built.model.events = [
        TextDelta(text="NOT_ENOUGH"),
        TextDelta(text="_EVIDENCE"),
        Completed(stop_reason="end", usage=Usage(model="claude-opus-5-5")),
    ]
    built.model.stop_citing()

    events = await built.run()

    assert [e for e in events if isinstance(e, Delta)] == []
    answer = answer_of(events)
    assert answer.outcome == "not_enough_evidence"
    assert answer.tips
    assert answer.closest_files


async def test_text_resembling_the_decline_word_is_released(built: Chat) -> None:
    built.model.events = [
        TextDelta(text="N"),
        TextDelta(text="ot much is here."),
        Completed(stop_reason="end", usage=Usage(model="claude-opus-5-5")),
    ]
    built.model.stop_citing()

    events = await built.run()

    assert "".join(e.text for e in events if isinstance(e, Delta)) == "Not much is here."


async def test_a_shortened_answer_is_marked(built: Chat) -> None:
    built.model.say(ANSWER, stop="max_tokens")

    answer = answer_of(await built.run())

    assert answer.truncated


async def test_a_refusal_saves_no_answer(built: Chat) -> None:
    built.model.say("I cannot", stop="refusal")

    error = error_of(await built.run())

    assert error.code == ErrorCode.MODEL_REFUSED
    assert [(m.role, m.status) for m in await built.messages()] == [("user", "failed")]


@pytest.mark.parametrize(
    "failure",
    [AppError(ErrorCode.ANSWER_SERVICE_UNAVAILABLE), RuntimeError("secret detail")],
)
async def test_a_failure_keeps_the_question(built: Chat, failure: Exception) -> None:
    built.model.error = failure

    error = error_of(await built.run())

    assert error.code in (ErrorCode.ANSWER_SERVICE_UNAVAILABLE, ErrorCode.INTERNAL_ERROR)
    assert "secret detail" not in error.message
    assert error.trace_id == "trace-1"
    assert [m.status for m in await built.messages()] == ["failed"]


async def test_a_stream_without_an_end_is_a_failure(built: Chat) -> None:
    built.model.events = [TextDelta(text="half")]
    built.model.stop_citing()

    error = error_of(await built.run())

    assert error.code == ErrorCode.ANSWER_SERVICE_UNAVAILABLE


async def test_a_failed_search_service_still_answers(built: Chat) -> None:
    built.search.system.embedder.error = AppError(ErrorCode.SEARCH_SERVICE_UNAVAILABLE)

    answer = answer_of(await built.run())

    assert answer.search_limited
    assert answer.outcome == "answered"


async def test_stopping_ends_the_model_call(built: Chat) -> None:
    holding(built)
    stream = await built.ask()
    await built.model.started.wait()

    stream.stop()
    await stream.closed()

    assert built.model.closed == 1
    assert [m.status for m in await built.messages()] == ["stopped"]


async def test_closing_the_reader_stops_the_answer(built: Chat) -> None:
    holding(built)
    stream = await built.ask()
    events = stream.events()
    await anext(events)
    await built.model.started.wait()

    await events.aclose()
    await stream.closed()

    assert [m.status for m in await built.messages()] == ["stopped"]


async def test_stopping_at_once_leaves_the_question_stopped(built: Chat) -> None:
    holding(built)
    stream = await built.ask()

    stream.stop()
    await stream.closed()

    assert [m.status for m in await built.messages()] == ["stopped"]


async def test_stopping_after_the_end_changes_nothing(built: Chat) -> None:
    stream = await built.ask()
    [event async for event in stream.events()]

    stream.stop()

    assert [m.status for m in await built.messages()] == ["done", "done"]


async def test_retry_asks_the_saved_question_again(built: Chat) -> None:
    built.model.error = AppError(ErrorCode.ANSWER_SERVICE_UNAVAILABLE)
    await built.run()
    failed = (await built.messages())[0]
    built.model.error = None

    answer_of(await built.run("ignored text", retry_of=failed.id))

    question, answer = await built.messages()
    assert question.id == failed.id
    assert question.content == QUESTION
    assert question.status == "done"
    assert answer.sequence == question.sequence + 1


async def test_an_earlier_question_can_be_retried_later(built: Chat) -> None:
    built.model.error = AppError(ErrorCode.ANSWER_SERVICE_UNAVAILABLE)
    await built.run("First?")
    first = (await built.messages())[0]
    built.model.error = None
    await built.run()

    await built.run("First?", retry_of=first.id)

    assert [(m.sequence, m.role) for m in await built.messages()] == [
        (0, "user"),
        (1, "assistant"),
        (2, "user"),
        (3, "assistant"),
    ]
    # Only what came before the retried question is its history.
    assert built.model.requests[-1].history == []


@pytest.mark.parametrize("target", ["answered", "answer", "unknown"])
async def test_only_a_stopped_or_failed_question_can_be_retried(built: Chat, target: str) -> None:
    await built.run()
    question, answer = await built.messages()
    chosen = {"answered": question.id, "answer": answer.id, "unknown": uuid4()}[target]

    with pytest.raises(AppError) as raised:
        await built.ask(retry_of=chosen)

    assert raised.value.code == ErrorCode.INVALID_RETRY


async def test_one_answer_per_conversation(built: Chat) -> None:
    holding(built)
    stream = await built.ask()

    with pytest.raises(AppError) as raised:
        await built.ask("Another?")

    assert raised.value.status == 409
    stream.stop()
    await stream.closed()
    built.model.hold = None
    answer_of(await built.run("Another?"))


async def test_two_questions_at_once_cannot_both_start(built: Chat) -> None:
    holding(built)

    results = await asyncio.gather(built.ask(), built.ask(), return_exceptions=True)

    assert sum(isinstance(r, AppError) for r in results) == 1
    await built.questions.shutdown()


async def test_conversations_answer_side_by_side(built: Chat) -> None:
    holding(built)
    other = await built.conversations.create(built.search.repository, None)

    await built.ask()
    await built.ask(conversation=other.id)

    await built.questions.shutdown()


@pytest.mark.parametrize("content", ["", "  \n ", "x" * 2_001])
async def test_empty_or_long_questions_are_refused(built: Chat, content: str) -> None:
    with pytest.raises(AppError) as raised:
        await built.ask(content)

    assert raised.value.code == ErrorCode.QUESTION_INVALID
    assert raised.value.details == {"limit": 2_000}
    assert await built.messages() == []


async def test_missing_settings_block_questions(built: Chat) -> None:
    built.missing.append("VOYAGE_APIKEY")

    with pytest.raises(AppError) as raised:
        await built.ask()

    assert raised.value.code == ErrorCode.NOT_CONFIGURED
    assert raised.value.details == {"missing": "VOYAGE_APIKEY"}


async def test_an_unknown_endpoint_is_refused(built: Chat) -> None:
    with pytest.raises(AppError) as raised:
        await built.ask(endpoint_id=uuid4())

    assert raised.value.code == ErrorCode.UNKNOWN_ENDPOINT
    assert await built.messages() == []
    answer_of(await built.run())


async def test_a_new_version_discards_the_answer(built: Chat) -> None:
    holding(built)
    stream = await built.ask()
    events = stream.events()
    await built.model.started.wait()
    upload = FakeUpload(zip_bytes([("app/new.py", b"y = 2\n")]))
    await built.search.system.service.reindex_zip(built.search.repository, upload)
    await built.search.system.run_next()
    assert built.model.hold is not None
    built.model.hold.set()

    error = error_of([event async for event in events])

    assert error.code == ErrorCode.REPOSITORY_CHANGED
    assert [m.status for m in await built.messages()] == ["failed"]


async def test_deleting_the_repository_stops_the_answer(built: Chat) -> None:
    holding(built)
    stream = await built.ask()
    events = stream.events()
    await built.model.started.wait()

    await built.search.system.service.delete(built.search.repository)

    error = error_of([event async for event in events])
    assert error.code == ErrorCode.NOT_FOUND
    assert built.model.closed == 1
    for table in ("conversation", "message", "citation", "answer_trace"):
        assert built.search.system.count(table) == 0


async def test_deleting_the_conversation_stops_the_answer(built: Chat) -> None:
    holding(built)
    stream = await built.ask()
    events = stream.events()
    await built.model.started.wait()

    await built.conversations.delete(built.conversation)

    assert error_of([event async for event in events]).code == ErrorCode.NOT_FOUND
    assert built.search.system.count("message") == 0


async def test_shutdown_ends_open_answers(built: Chat) -> None:
    holding(built)
    stream = await built.ask()
    events = stream.events()
    await built.model.started.wait()

    await built.questions.shutdown()

    error = error_of([event async for event in events])
    assert error.code == ErrorCode.ANSWER_SERVICE_UNAVAILABLE
    assert [m.status for m in await built.messages()] == ["stopped"]


async def test_follow_ups_carry_history(built: Chat) -> None:
    await built.run()

    await built.run("What calls it?")

    assert len(built.model.rewrites) == 1
    history = built.model.requests[-1].history
    assert [turn.content for turn in history] == [QUESTION, ANSWER]
    assert not (await built.messages())[-1].history_trimmed


async def test_long_history_is_marked_as_trimmed(
    make_settings: Callable[..., Settings], database: Database
) -> None:
    built = await chat(make_settings(history_max_tokens=1), database)
    await built.run()

    answer = answer_of(await built.run())

    assert answer.history_trimmed


async def test_no_questions_start_once_shutdown_has_begun(built: Chat) -> None:
    holding(built)
    stream = await built.ask()
    events = stream.events()
    await built.model.started.wait()

    built.questions.begin_shutdown()

    assert error_of([event async for event in events]).code == (
        ErrorCode.ANSWER_SERVICE_UNAVAILABLE
    )
    with pytest.raises(AppError) as raised:
        await built.ask("Another?")
    assert raised.value.code == ErrorCode.ANSWER_SERVICE_UNAVAILABLE
    assert [m.status for m in await built.messages()] == ["stopped"]


async def test_facts_are_sent_as_evidence(built: Chat) -> None:
    await built.run("What are the main dependencies used for?")

    sent = {source.path: source.text for source in built.model.requests[-1].sources}
    assert "fastapi" in sent["pyproject.toml"]
