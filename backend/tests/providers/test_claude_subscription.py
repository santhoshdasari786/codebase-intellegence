import asyncio
import json
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.core.errors import AppError, ErrorCode
from app.core.settings import Settings
from app.providers.claude_subscription import SubscriptionAnswerModel
from app.providers.llm import (
    AnswerEvent,
    AnswerRequest,
    CitationMark,
    Completed,
    Source,
    TextDelta,
    Turn,
    build_answer_model,
)

REQUEST = AnswerRequest(
    system="Answer from the sources.",
    sources=[Source(label="S1", path="app/auth.py", line_start=6, line_end=7, text="a = 1\nb = 2")],
    history=[Turn(role="user", content="Earlier?"), Turn(role="assistant", content="Yes.")],
    question="How are passwords hashed?",
)


class FakeClaude:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir()
        script = (Path(__file__).parent / "fake_claude.py").read_text()
        shutil.copy(Path(__file__).parent / "fake_claude.py", folder / "fake_claude.py")
        assert script
        self.program = folder / "claude"
        self.program.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "{folder / "fake_claude.py"}" "$@"\n'
        )
        self.program.chmod(0o755)
        self.mode("ok")

    def mode(self, name: str) -> None:
        (self.folder / "mode").write_text(name)

    def calls(self) -> list[dict[str, Any]]:
        log = self.folder / "calls.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key-that-must-not-travel")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token-that-must-not-travel")
    for name in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_MAX_OUTPUT_TOKENS", "CLAUDE_CODE_OAUTH_TOKEN"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    return FakeClaude(tmp_path / "fake")


Make = Callable[..., SubscriptionAnswerModel]


@pytest.fixture
def make(make_settings: Callable[..., Settings], fake: FakeClaude) -> Make:
    def build(**values: Any) -> SubscriptionAnswerModel:
        values = {
            "claude_bin": str(fake.program),
            "claude_code_oauth_token": "oauth-test-token",
        } | values
        return SubscriptionAnswerModel(make_settings(**values))

    return build


async def collect(model: SubscriptionAnswerModel) -> list[AnswerEvent]:
    return [event async for event in model.stream(REQUEST)]


def text_of(events: list[AnswerEvent]) -> str:
    return "".join(e.text for e in events if isinstance(e, TextDelta))


async def failure(model: SubscriptionAnswerModel) -> AppError:
    with pytest.raises(AppError) as caught:
        await collect(model)
    return caught.value


async def test_text_citations_and_usage_stream_out(make: Make) -> None:
    events = await collect(make())

    assert text_of(events) == "Passwords are hashed."
    marks = [e for e in events if isinstance(e, CitationMark)]
    assert [(m.source, m.line_start, m.line_end) for m in marks] == [("S1", 6, 7)]
    done = events[-1]
    assert isinstance(done, Completed)
    assert done.stop_reason == "end"
    assert done.usage.input_tokens == 314
    assert done.usage.output_tokens == 20
    assert done.usage.model == "claude-opus-5-5"


async def test_the_call_is_isolated(
    make: Make, fake: FakeClaude, make_settings: Callable[..., Settings], tmp_path: Path
) -> None:
    await collect(make(llm_effort="medium", llm_max_output_tokens=1234))

    [call] = fake.calls()
    argv = call["argv"]
    assert "--strict-mcp-config" in argv
    assert "--no-session-persistence" in argv
    assert "--disable-slash-commands" in argv
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--effort") + 1] == "medium"
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5"
    assert argv[argv.index("--system-prompt") + 1] == REQUEST.system
    assert "--dangerously-skip-permissions" not in argv
    env = call["env"]
    assert "ANTHROPIC_API_KEY" not in env
    assert "ANTHROPIC_AUTH_TOKEN" not in env
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "oauth-test-token"
    assert env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "1234"
    data = tmp_path / "data"
    assert Path(env["CLAUDE_CONFIG_DIR"]).resolve() == (data / "claude" / "config").resolve()
    assert Path(call["cwd"]).resolve() == (data / "claude" / "work").resolve()
    assert call["cwd_files"] == []


async def test_sources_go_in_the_prompt_with_line_numbers(make: Make, fake: FakeClaude) -> None:
    await collect(make())

    [call] = fake.calls()
    prompt = call["stdin"]
    assert '<source id="S1" path="app/auth.py" lines="6-7">' in prompt
    assert "6| a = 1\n7| b = 2\n</source>" in prompt
    assert "Earlier?" in prompt
    assert prompt.rstrip().endswith("How are passwords hashed?")
    assert "How are passwords hashed?" not in " ".join(call["argv"])


async def test_without_a_token_the_machine_login_is_used(make: Make, fake: FakeClaude) -> None:
    await collect(make(claude_code_oauth_token=None))

    env = fake.calls()[0]["env"]
    assert "CLAUDE_CONFIG_DIR" not in env
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env


async def test_answers_mentioning_error_words_are_not_errors(make: Make, fake: FakeClaude) -> None:
    fake.mode("words")

    events = await collect(make())

    assert "unauthorized" in text_of(events)
    assert isinstance(events[-1], Completed)


@pytest.mark.parametrize(
    ("mode", "code", "calls"),
    [
        ("auth", ErrorCode.NOT_CONFIGURED, 1),
        ("limit", ErrorCode.ANSWER_SERVICE_UNAVAILABLE, 1),
        ("error", ErrorCode.ANSWER_SERVICE_UNAVAILABLE, 2),
        ("error-after-text", ErrorCode.ANSWER_SERVICE_UNAVAILABLE, 1),
        ("no-result", ErrorCode.ANSWER_SERVICE_UNAVAILABLE, 1),
    ],
)
async def test_failures(
    make: Make, fake: FakeClaude, mode: str, code: ErrorCode, calls: int
) -> None:
    fake.mode(mode)

    error = await failure(make())

    assert error.code is code
    assert "oauth-test-token" not in error.message
    assert len(fake.calls()) == calls


async def test_one_retry_before_text_starts(make: Make, fake: FakeClaude) -> None:
    fake.mode("error-once")

    events = await collect(make())

    assert text_of(events) == "Recovered."
    assert len(fake.calls()) == 2


async def test_the_output_limit_gives_a_shortened_answer(make: Make, fake: FakeClaude) -> None:
    fake.mode("max-tokens")

    events = await collect(make())

    assert text_of(events).startswith("A long answer")
    assert isinstance(events[-1], Completed)
    assert events[-1].stop_reason == "max_tokens"


async def test_a_refusal_is_reported(make: Make, fake: FakeClaude) -> None:
    fake.mode("refusal")

    events = await collect(make())

    assert isinstance(events[-1], Completed)
    assert events[-1].stop_reason == "refusal"


@pytest.mark.parametrize(
    ("mode", "values"),
    [
        ("slow-start", {"answer_first_text_timeout_seconds": 1.0}),
        (
            "slow-end",
            {"answer_total_timeout_seconds": 1.5, "answer_first_text_timeout_seconds": 5.0},
        ),
    ],
)
async def test_timeouts_end_the_process(
    make: Make, fake: FakeClaude, mode: str, values: dict[str, float]
) -> None:
    fake.mode(mode)

    error = await asyncio.wait_for(failure(make(**values)), 15)

    assert error.code is ErrorCode.ANSWER_SERVICE_UNAVAILABLE
    for call in fake.calls():
        await gone(call["pid"])


async def gone(pid: int) -> None:
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        await asyncio.sleep(0.05)
    raise AssertionError("the process is still running")


async def test_closing_the_stream_ends_the_process(make: Make, fake: FakeClaude) -> None:
    fake.mode("slow-end")
    stream = make().stream(REQUEST)

    first = await asyncio.wait_for(anext(stream), 10)
    await stream.aclose()

    assert isinstance(first, TextDelta)
    await gone(fake.calls()[0]["pid"])


async def test_a_cancelled_task_ends_the_process(make: Make, fake: FakeClaude) -> None:
    fake.mode("slow-end")
    model = make()
    task = asyncio.create_task(collect(model))
    for _ in range(200):
        if fake.calls():
            break
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.2)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    await gone(fake.calls()[0]["pid"])


async def test_a_missing_program(make: Make) -> None:
    error = await failure(make(claude_bin="/nonexistent/claude"))

    assert error.code is ErrorCode.NOT_CONFIGURED
    assert "claude" in error.message


async def test_a_follow_up_is_rewritten_as_structured_output(make: Make, fake: FakeClaude) -> None:
    fake.mode("structured")

    rewrite = await make(query_model="claude-haiku-5-5").rewrite(
        "Rewrite.", [Turn(role="user", content="How do sessions work?")], "and how long?"
    )

    assert rewrite.question.query == "session expiry"
    assert rewrite.question.identifiers == ["SESSION_SECONDS"]
    assert rewrite.usage.model == "claude-haiku-5-5"
    argv = fake.calls()[0]["argv"]
    assert "--json-schema" in argv
    assert argv[argv.index("--model") + 1] == "claude-haiku-5-5"
    assert "How do sessions work?" in fake.calls()[0]["stdin"]


async def test_a_rewrite_that_does_not_fit_fails(make: Make, fake: FakeClaude) -> None:
    fake.mode("bad-structured")

    with pytest.raises(AppError) as caught:
        await make().rewrite("Rewrite.", [], "and?")

    assert caught.value.code is ErrorCode.ANSWER_SERVICE_UNAVAILABLE


def test_configuration_chooses_the_service(
    make_settings: Callable[..., Settings],
) -> None:
    assert build_answer_model(make_settings()).provider == "subscription"
    assert build_answer_model(make_settings(llm_provider="api")).provider == "api"
