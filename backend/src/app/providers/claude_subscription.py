"""Answers through the owner's Claude subscription, using `claude-lite-llm`.

The wrapper runs the Claude Code CLI once per call, with no tools, an empty working
folder, and none of this machine's settings or instruction files (decision 0009).
"""

import asyncio
import html
import os
import re
import time
from collections.abc import AsyncGenerator
from contextlib import aclosing

from claude_lite_llm import ClaudeClient
from claude_lite_llm.exceptions import (
    ClaudeAuthError,
    ClaudeCLINotFoundError,
    ClaudeError,
    ClaudeRateLimitError,
)
from claude_lite_llm.types import StreamChunk, UsageInfo
from pydantic import ValidationError

from app.answering.markers import MarkerParser
from app.core.errors import AppError, ErrorCode
from app.core.logging import get_logger
from app.core.settings import Settings
from app.providers.llm import (
    AnswerEvent,
    AnswerRequest,
    Completed,
    Rewrite,
    RewrittenQuestion,
    StopReason,
    Turn,
    Usage,
)

# The start of a tag that delimits sources in the prompt.
_TAG = re.compile(r"<(/?source|/?earlier_conversation)", re.IGNORECASE)
# One retry, and only while no text has arrived.
ATTEMPTS = 2
# The CLI reports a reached output limit as a failure naming it, not as a stop reason.
_OUTPUT_LIMIT = "output token maximum"


def render_prompt(request: AnswerRequest) -> str:
    """History, then the sources with their file line numbers, then the question."""

    parts: list[str] = []
    if request.history:
        turns = "\n".join(f"{turn.role}: {turn.content}" for turn in request.history)
        parts.append(
            "<earlier_conversation>\nContext only. Do not cite it.\n"
            f"{turns}\n</earlier_conversation>"
        )
    for source in request.sources:
        numbered = "\n".join(
            # Repository text must not be able to end its source or start another.
            f"{number}| {_TAG.sub(r'<\\\1', line)}"
            for number, line in enumerate(source.text.split("\n"), source.line_start)
            if number <= source.line_end
        )
        parts.append(
            f'<source id="{source.label}" path="{html.escape(source.path)}" '
            f'lines="{source.line_start}-{source.line_end}">\n{numbered}\n</source>'
        )
    parts.append(f"Question: {request.question}")
    return "\n\n".join(parts)


def _unavailable(reason: str) -> AppError:
    return AppError(
        ErrorCode.ANSWER_SERVICE_UNAVAILABLE, f"The answer service is unavailable: {reason}."
    )


def _translate(error: Exception) -> AppError:
    """The wrapper's failures as the application's, without their own text."""

    get_logger(__name__).warning("provider.failed", service="claude", error=type(error).__name__)
    if isinstance(error, ClaudeCLINotFoundError):
        return AppError(
            ErrorCode.NOT_CONFIGURED,
            "The claude program was not found. Install Claude Code or set CLAUDE_BIN.",
        )
    if isinstance(error, ClaudeAuthError):
        return AppError(
            ErrorCode.NOT_CONFIGURED,
            "Claude is not signed in. Set CLAUDE_CODE_OAUTH_TOKEN, or sign in with `claude`.",
        )
    if isinstance(error, ClaudeRateLimitError):
        return _unavailable("the usage limit of the subscription is reached")
    if isinstance(error, TimeoutError):
        return _unavailable("it took too long")
    return _unavailable("the call failed")


def _usage(model: str, info: UsageInfo | None) -> Usage:
    if info is None:
        return Usage(model=model)
    return Usage(
        model=model,
        input_tokens=info.input_tokens
        + info.cache_creation_input_tokens
        + info.cache_read_input_tokens,
        output_tokens=info.output_tokens,
    )


def _stop_reason(reason: str | None) -> StopReason:
    if reason == "refusal":
        return "refusal"
    return "max_tokens" if reason == "max_tokens" else "end"


class SubscriptionAnswerModel:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        home = settings.data_dir.resolve() / "claude"
        self._work = home / "work"
        self._config = home / "config"

    @property
    def provider(self) -> str:
        return "subscription"

    def _client(self) -> ClaudeClient:
        settings = self._settings
        self._work.mkdir(parents=True, exist_ok=True)
        token = settings.claude_code_oauth_token
        # The wrapper starts the CLI with this process's environment.
        os.environ["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(settings.llm_max_output_tokens)
        if token is not None:
            # A private settings folder keeps the signed-in account's details out of calls.
            self._config.mkdir(parents=True, exist_ok=True)
            os.environ["CLAUDE_CONFIG_DIR"] = str(self._config)
        return ClaudeClient(
            token=None if token is None else token.get_secret_value(),
            claude_path=settings.claude_bin,
            # Settings come from the application, not from a `.env` the wrapper finds.
            env_file=os.devnull,
            cwd=self._work,
        )

    async def _chunks(
        self, client: ClaudeClient, request: AnswerRequest
    ) -> AsyncGenerator[StreamChunk]:
        """The wrapper's stream with the first-text and total time limits applied."""

        started = time.monotonic()
        total = self._settings.answer_total_timeout_seconds
        deadline = started + total
        first_by = min(deadline, started + self._settings.answer_first_text_timeout_seconds)
        stream = client.astream_completion(
            render_prompt(request),
            system_prompt=request.system,
            model=self._settings.llm_model,
            tools="",
            effort=self._settings.llm_effort,
            timeout=total,
        )
        async with aclosing(stream):
            waiting_for_text = True
            while True:
                limit = first_by if waiting_for_text else deadline
                try:
                    async with asyncio.timeout(max(0.0, limit - time.monotonic())):
                        chunk = await anext(stream)
                except StopAsyncIteration:
                    return
                waiting_for_text = waiting_for_text and not chunk.text
                yield chunk

    async def stream(self, request: AnswerRequest) -> AsyncGenerator[AnswerEvent]:
        model = self._settings.llm_model
        parser = MarkerParser()
        sent = False
        for attempt in range(1, ATTEMPTS + 1):
            try:
                client = self._client()
                async with aclosing(self._chunks(client, request)) as chunks:
                    async for chunk in chunks:
                        for event in parser.feed(chunk.text):
                            sent = True
                            yield event
                        if chunk.is_finished:
                            for event in parser.finish():
                                yield event
                            yield Completed(
                                stop_reason=_stop_reason(chunk.finish_reason),
                                usage=_usage(model, chunk.usage),
                            )
                            return
                raise _unavailable("the answer ended without finishing")
            except (ClaudeError, TimeoutError) as error:
                if sent and _OUTPUT_LIMIT in str(error):
                    for event in parser.finish():
                        yield event
                    yield Completed(stop_reason="max_tokens", usage=Usage(model=model))
                    return
                lasting = isinstance(
                    error,
                    (ClaudeAuthError, ClaudeRateLimitError, ClaudeCLINotFoundError, TimeoutError),
                )
                if sent or lasting or attempt == ATTEMPTS:
                    raise _translate(error) from error
                get_logger(__name__).warning(
                    "provider.retry", service="claude", attempt=attempt, wait=0
                )
                parser = MarkerParser()

    async def rewrite(self, system: str, history: list[Turn], question: str) -> Rewrite:
        model = self._settings.query_model
        turns = "\n".join(f"{turn.role}: {turn.content}" for turn in history)
        prompt = (
            f"<earlier_conversation>\n{turns}\n</earlier_conversation>\n\nFollow-up: {question}"
        )
        try:
            async with asyncio.timeout(self._settings.answer_first_text_timeout_seconds):
                response = await self._client().acompletion(
                    prompt,
                    system_prompt=system,
                    model=model,
                    tools="",
                    effort="low",
                    json_schema=RewrittenQuestion,
                    timeout=self._settings.answer_total_timeout_seconds,
                )
            rewritten = RewrittenQuestion.model_validate(response.structured_output)
        except (ClaudeError, TimeoutError) as error:
            raise _translate(error) from error
        except ValidationError as error:
            raise _unavailable("it sent an unexpected answer") from error
        return Rewrite(question=rewritten, usage=_usage(model, response.usage))
