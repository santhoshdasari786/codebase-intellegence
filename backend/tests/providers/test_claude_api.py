import asyncio
from collections.abc import Callable
from types import SimpleNamespace as Make
from typing import Any

import anthropic
import httpx2
import pytest

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.providers.claude_api import ApiAnswerModel, blocks_of
from app.providers.llm import (
    AnswerEvent,
    AnswerRequest,
    CitationMark,
    Completed,
    RewrittenQuestion,
    Source,
    TextDelta,
    Turn,
)

SOURCE = Source(label="S1", path="app/auth.py", line_start=10, line_end=14, text="a\n\nb\nc\n")
REQUEST = AnswerRequest(
    system="Instructions.",
    sources=[SOURCE],
    history=[Turn(role="user", content="Q1"), Turn(role="assistant", content="A1")],
    question="Q2",
)


def delta(**values: Any) -> Any:
    return Make(type="content_block_delta", delta=Make(**values))


def citation(start: int, end: int, document: int = 0) -> Any:
    found = Make(
        type="content_block_location",
        document_index=document,
        start_block_index=start,
        end_block_index=end,
    )
    return delta(type="citations_delta", citation=found)


EVENTS = [
    citation(1, 3),
    delta(type="text_delta", text="It hashes "),
    delta(type="text_delta", text="passwords."),
    Make(type="content_block_stop"),
    delta(type="thinking_delta", thinking="hidden"),
    delta(type="text_delta", text=" Done."),
    Make(type="content_block_stop"),
]


def message(stop_reason: str = "end_turn", **values: Any) -> Any:
    usage = Make(
        input_tokens=100,
        output_tokens=40,
        cache_creation_input_tokens=5,
        cache_read_input_tokens=None,
        iterations=values.pop("iterations", None),
    )
    return Make(stop_reason=stop_reason, usage=usage, model="claude-opus-5-5", content=[])


class FakeStream:
    def __init__(
        self, events: list[Any], final: Any, error: Exception | None, delay: float
    ) -> None:
        self.events, self.final, self.error, self.delay = events, final, error, delay
        self.closed = False

    async def __aenter__(self) -> "FakeStream":
        if self.error:
            raise self.error
        return self

    async def __aexit__(self, *_: object) -> None:
        self.closed = True

    async def __aiter__(self) -> Any:
        await asyncio.sleep(self.delay)
        for event in self.events:
            yield event

    async def get_final_message(self) -> Any:
        return self.final


class FakeAnthropic:
    def __init__(
        self,
        events: list[Any] | None = None,
        final: Any = None,
        error: Exception | None = None,
        delay: float = 0,
        parsed: Any = None,
    ) -> None:
        self.calls: list[dict[str, Any]] = []
        self.made = FakeStream(
            EVENTS if events is None else events, final or message(), error, delay
        )
        self.parsed = parsed
        self.error = error
        self.beta = Make(messages=Make(stream=self._stream, parse=self._parse))

    def _stream(self, **values: Any) -> FakeStream:
        self.calls.append(values)
        return self.made

    async def _parse(self, **values: Any) -> Any:
        self.calls.append(values)
        if self.error:
            raise self.error
        answer = message()
        answer.parsed_output = self.parsed
        return answer


Build = Callable[..., ApiAnswerModel]


@pytest.fixture
def build(make_settings: Callable[..., Settings]) -> Build:
    def make(client: FakeAnthropic | None, **values: Any) -> ApiAnswerModel:
        settings = make_settings(llm_provider="api", **values)
        return ApiAnswerModel(settings, client)  # pyright: ignore[reportArgumentType]

    return make


async def collect(model: ApiAnswerModel) -> list[AnswerEvent]:
    return [event async for event in model.stream(REQUEST)]


def test_blank_lines_belong_to_the_next_block() -> None:
    assert blocks_of(SOURCE) == [("a", 10, 10), ("\nb", 11, 12), ("c\n", 13, 14)]
    only_blank = Source(label="S2", path="x", line_start=1, line_end=2, text="\n")
    assert blocks_of(only_blank) == [("\n", 1, 2)]


async def test_the_request(build: Build) -> None:
    client = FakeAnthropic()

    await collect(build(client, llm_effort="medium", llm_max_output_tokens=999))

    [call] = client.calls
    assert call["model"] == "claude-opus-5-5"
    assert call["max_tokens"] == 999
    assert call["system"] == "Instructions."
    assert call["output_config"] == {"effort": "medium"}
    assert call["fallbacks"] == "default"
    assert call["betas"] == ["server-side-fallback-2026-07-01"]
    assert "tools" not in call
    assert "temperature" not in call
    messages = call["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    document, question = messages[-1]["content"]
    assert document["type"] == "document"
    assert document["title"] == "app/auth.py"
    assert document["citations"] == {"enabled": True}
    assert [b["text"] for b in document["source"]["content"]] == ["a", "\nb", "c\n"]
    assert question == {"type": "text", "text": "Q2"}


async def test_fallbacks_can_be_turned_off(build: Build) -> None:
    client = FakeAnthropic()

    await collect(build(client, llm_fallbacks_enabled=False))

    assert "fallbacks" not in client.calls[0]
    assert "betas" not in client.calls[0]


async def test_text_citations_and_usage(build: Build) -> None:
    client = FakeAnthropic()

    events = await collect(build(client))

    text = "".join(e.text for e in events if isinstance(e, TextDelta))
    assert text == "It hashes passwords. Done."
    [mark] = [e for e in events if isinstance(e, CitationMark)]
    assert (mark.source, mark.line_start, mark.line_end) == ("S1", 11, 14)
    # The mark belongs to the end of the block it was attached to.
    assert text[: mark.position] == "It hashes passwords."
    done = events[-1]
    assert isinstance(done, Completed)
    assert (done.usage.input_tokens, done.usage.output_tokens) == (105, 40)
    assert done.fallback_used is False
    assert client.made.closed


@pytest.mark.parametrize("found", [citation(0, 9), citation(2, 1), citation(0, 1, document=4)])
async def test_citations_outside_what_was_sent_are_dropped(build: Build, found: Any) -> None:
    client = FakeAnthropic([found, *EVENTS[1:4]])

    events = await collect(build(client))

    assert not [e for e in events if isinstance(e, CitationMark)]


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("end_turn", "end"),
        ("max_tokens", "max_tokens"),
        ("refusal", "refusal"),
        ("stop_sequence", "end"),
    ],
)
async def test_stop_reasons(build: Build, reason: str, expected: str) -> None:
    events = await collect(build(FakeAnthropic(final=message(reason))))

    done = events[-1]
    assert isinstance(done, Completed)
    assert done.stop_reason == expected


async def test_a_fallback_is_noted(build: Build) -> None:
    final = message(iterations=[Make(type="fallback_message")])

    events = await collect(build(FakeAnthropic(final=final)))

    done = events[-1]
    assert isinstance(done, Completed)
    assert done.fallback_used


def status_error(kind: type[anthropic.APIStatusError], status: int) -> Exception:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(status, request=request)
    return kind("secret detail", response=response, body=None)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (status_error(anthropic.AuthenticationError, 401), ErrorCode.NOT_CONFIGURED),
        (status_error(anthropic.PermissionDeniedError, 403), ErrorCode.NOT_CONFIGURED),
        (status_error(anthropic.RateLimitError, 429), ErrorCode.ANSWER_SERVICE_UNAVAILABLE),
        (status_error(anthropic.InternalServerError, 500), ErrorCode.ANSWER_SERVICE_UNAVAILABLE),
        (
            anthropic.APIConnectionError(
                request=httpx2.Request("POST", "https://api.anthropic.com")
            ),
            ErrorCode.ANSWER_SERVICE_UNAVAILABLE,
        ),
    ],
)
async def test_failures_hide_their_detail(build: Build, error: Exception, code: ErrorCode) -> None:
    with pytest.raises(AppError) as caught:
        await collect(build(FakeAnthropic(error=error)))

    assert caught.value.code is code
    assert "secret detail" not in caught.value.message


async def test_slow_first_text_times_out(build: Build) -> None:
    client = FakeAnthropic(delay=5)

    with pytest.raises(AppError) as caught:
        await collect(build(client, answer_first_text_timeout_seconds=0.1))

    assert caught.value.code is ErrorCode.ANSWER_SERVICE_UNAVAILABLE
    assert client.made.closed


async def test_a_missing_key(build: Build) -> None:
    with pytest.raises(AppError) as caught:
        await collect(build(None))

    assert caught.value.code is ErrorCode.NOT_CONFIGURED
    assert "ANTHROPIC_API_KEY" in caught.value.message


async def test_rewrite_uses_structured_output(build: Build) -> None:
    rewritten = RewrittenQuestion(query="standalone")
    client = FakeAnthropic(parsed=rewritten)

    result = await build(client, query_model="claude-haiku-5-5").rewrite(
        "Rewrite.", [Turn(role="user", content="Q1")], "and?"
    )

    assert result.question == rewritten
    assert result.usage.model == "claude-haiku-5-5"
    [call] = client.calls
    assert call["output_format"] is RewrittenQuestion
    assert call["model"] == "claude-haiku-5-5"
    assert "Q1" in call["messages"][0]["content"]


async def test_a_rewrite_without_output_fails(build: Build) -> None:
    with pytest.raises(AppError):
        await build(FakeAnthropic(parsed=None)).rewrite("s", [], "q")


async def test_haiku_gets_no_fallback_option(build: Build) -> None:
    client = FakeAnthropic()

    await collect(build(client, llm_model="claude-haiku-5-5"))

    assert "fallbacks" not in client.calls[0]
    assert "betas" not in client.calls[0]
