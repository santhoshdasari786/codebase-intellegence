"""Answers through the Anthropic API, with the service's own citations."""

import asyncio
from collections.abc import AsyncGenerator
from typing import Any, Literal, cast

import anthropic

from app.core.errors import AppError, ErrorCode
from app.core.logging import get_logger
from app.core.settings import Settings
from app.providers.llm import (
    AnswerEvent,
    AnswerRequest,
    CitationMark,
    Completed,
    Rewrite,
    RewrittenQuestion,
    Source,
    StopReason,
    TextDelta,
    Turn,
    Usage,
)

# Retries before text starts, done by the SDK.
MAX_RETRIES = 2
REWRITE_MAX_TOKENS = 2_000
FALLBACK_BETA: Literal["server-side-fallback-2026-07-01"] = "server-side-fallback-2026-07-01"


def blocks_of(source: Source) -> list[tuple[str, int, int]]:
    """The source as citable blocks of (text, first line, last line).

    Each non-blank line is a block; blank lines belong to the next one, and trailing
    blank lines to the last.
    """

    lines = source.text.split("\n")[: source.line_end - source.line_start + 1]
    blocks: list[tuple[str, int, int]] = []
    waiting: list[str] = []
    first = source.line_start
    for number, line in enumerate(lines, source.line_start):
        waiting.append(line)
        if line.strip():
            blocks.append(("\n".join(waiting), first, number))
            waiting, first = [], number + 1
    if waiting:
        if blocks:
            text, start, _ = blocks.pop()
            blocks.append(("\n".join([text, *waiting]), start, source.line_end))
        else:
            blocks.append(("\n".join(waiting) or "\n", first, source.line_end))
    return blocks


def _translate(error: Exception) -> AppError:
    # The service's message is left out: it can repeat what was sent.
    get_logger(__name__).warning("provider.failed", service="anthropic", error=type(error).__name__)
    if isinstance(error, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return AppError(
            ErrorCode.NOT_CONFIGURED, "Anthropic refused the key. Check ANTHROPIC_API_KEY."
        )
    if isinstance(error, anthropic.RateLimitError):
        reason = "it is limiting requests"
    elif isinstance(error, TimeoutError):
        reason = "it took too long"
    else:
        reason = "the call failed"
    return AppError(
        ErrorCode.ANSWER_SERVICE_UNAVAILABLE, f"The answer service is unavailable: {reason}."
    )


def _usage(model: str, usage: Any) -> Usage:
    # `Any` because the SDK's usage object differs between its stable and beta types.
    cached = (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0)
    return Usage(
        model=model,
        input_tokens=usage.input_tokens + cached,
        output_tokens=usage.output_tokens,
    )


def _stop_reason(reason: str | None) -> StopReason:
    if reason == "refusal":
        return "refusal"
    return "max_tokens" if reason == "max_tokens" else "end"


class ApiAnswerModel:
    def __init__(self, settings: Settings, client: anthropic.AsyncAnthropic | None) -> None:
        self._settings = settings
        self._anthropic = client

    @classmethod
    def from_settings(cls, settings: Settings) -> "ApiAnswerModel":
        key = settings.anthropic_api_key
        client = None
        if key is not None:
            client = anthropic.AsyncAnthropic(
                api_key=key.get_secret_value(), max_retries=MAX_RETRIES
            )
        return cls(settings, client)

    @property
    def provider(self) -> str:
        return "api"

    def _client(self) -> anthropic.AsyncAnthropic:
        if self._anthropic is None:
            raise AppError(
                ErrorCode.NOT_CONFIGURED, "Set ANTHROPIC_API_KEY to use the Anthropic API."
            )
        return self._anthropic

    def _parameters(
        self, request: AnswerRequest, blocks: list[list[tuple[str, int, int]]]
    ) -> dict[str, Any]:
        # `Any` because these are the SDK's request dictionaries, built piece by piece.
        documents: list[dict[str, Any]] = [
            {
                "type": "document",
                "title": source.path,
                "context": f"Lines {source.line_start}-{source.line_end}",
                "source": {
                    "type": "content",
                    "content": [{"type": "text", "text": text} for text, _, _ in found],
                },
                "citations": {"enabled": True},
            }
            for source, found in zip(request.sources, blocks, strict=True)
        ]
        messages: list[dict[str, Any]] = [
            {"role": turn.role, "content": turn.content} for turn in request.history
        ]
        messages.append(
            {"role": "user", "content": [*documents, {"type": "text", "text": request.question}]}
        )
        values: dict[str, Any] = {
            "model": self._settings.llm_model,
            "max_tokens": self._settings.llm_max_output_tokens,
            "system": request.system,
            "messages": messages,
            "output_config": {"effort": self._settings.llm_effort},
        }
        # Haiku has no server-side fallback and would refuse the option.
        supported = not self._settings.llm_model.startswith("claude-haiku")
        if self._settings.llm_fallbacks_enabled and supported:
            values["betas"] = [FALLBACK_BETA]
            values["fallbacks"] = "default"
        return values

    async def stream(self, request: AnswerRequest) -> AsyncGenerator[AnswerEvent]:
        client = self._client()
        blocks = [blocks_of(source) for source in request.sources]
        first_text = self._settings.answer_first_text_timeout_seconds
        waiting: list[tuple[str, int, int]] = []
        sent = 0
        try:
            async with asyncio.timeout(first_text) as limit:
                async with client.beta.messages.stream(
                    **self._parameters(request, blocks)
                ) as stream:
                    # `Any`: the stream mixes many event types, read by their `type`.
                    async for event in cast("Any", stream):
                        if event.type == "content_block_delta":
                            delta = event.delta
                            if delta.type == "text_delta" and delta.text:
                                limit.reschedule(None)
                                sent += len(delta.text)
                                yield TextDelta(text=delta.text)
                            elif delta.type == "citations_delta":
                                found = self._lines(delta.citation, request, blocks)
                                if found is not None:
                                    waiting.append(found)
                        elif event.type == "content_block_stop":
                            # Citations belong to the whole block, so they follow it.
                            for label, start, end in waiting:
                                yield CitationMark(
                                    source=label, line_start=start, line_end=end, position=sent
                                )
                            waiting.clear()
                    final = await stream.get_final_message()
        except (anthropic.APIError, TimeoutError) as error:
            raise _translate(error) from error
        iterations = cast("list[Any]", getattr(final.usage, "iterations", None) or [])
        yield Completed(
            stop_reason=_stop_reason(final.stop_reason),
            usage=_usage(final.model, final.usage),
            fallback_used=any(item.type == "fallback_message" for item in iterations),
        )

    @staticmethod
    def _lines(
        citation: Any, request: AnswerRequest, blocks: list[list[tuple[str, int, int]]]
    ) -> tuple[str, int, int] | None:
        """The source and lines of a returned block range, if it is one that was sent."""

        if citation.type != "content_block_location":
            return None
        document = cast("int", citation.document_index)
        if not 0 <= document < len(blocks):
            return None
        first = cast("int", citation.start_block_index)
        last = cast("int", citation.end_block_index)
        if not 0 <= first < last <= len(blocks[document]):
            return None
        return (
            request.sources[document].label,
            blocks[document][first][1],
            blocks[document][last - 1][2],
        )

    async def rewrite(self, system: str, history: list[Turn], question: str) -> Rewrite:
        client = self._client()
        model = self._settings.query_model
        turns = "\n".join(f"{turn.role}: {turn.content}" for turn in history)
        prompt = (
            f"<earlier_conversation>\n{turns}\n</earlier_conversation>\n\nFollow-up: {question}"
        )
        try:
            async with asyncio.timeout(self._settings.answer_first_text_timeout_seconds):
                answer = await client.beta.messages.parse(
                    model=model,
                    max_tokens=REWRITE_MAX_TOKENS,
                    system=system,
                    messages=[{"role": "user", "content": prompt}],
                    output_format=RewrittenQuestion,
                )
        except (anthropic.APIError, TimeoutError, ValueError) as error:
            raise _translate(error) from error
        if answer.parsed_output is None:
            raise AppError(ErrorCode.ANSWER_SERVICE_UNAVAILABLE)
        return Rewrite(question=answer.parsed_output, usage=_usage(model, answer.usage))
