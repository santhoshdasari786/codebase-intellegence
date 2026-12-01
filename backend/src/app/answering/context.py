"""Build what the model is given: instructions, numbered sources, history and question."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.answering.prompts import system_prompt
from app.core.settings import Settings
from app.providers.llm import AnswerRequest, Source, Turn
from app.retrieval.models import Candidate

CHARS_PER_TOKEN = 4
MAX_HISTORY_TURNS = 6


class BuiltContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request: AnswerRequest
    # The file each source came from, in the order of the sources.
    file_ids: list[str]
    # Earlier turns were left out.
    history_trimmed: bool


def history_turns(exchanges: list[tuple[str, str]], max_tokens: int) -> tuple[list[Turn], bool]:
    """The latest question and answer pairs that fit, oldest first."""

    kept: list[tuple[str, str]] = []
    left = max_tokens * CHARS_PER_TOKEN
    for question, answer in reversed(exchanges[-MAX_HISTORY_TURNS:]):
        left -= len(question) + len(answer)
        if left < 0:
            break
        kept.append((question, answer))
    turns = [
        turn
        for question, answer in reversed(kept)
        for turn in (
            Turn(role="user", content=question),
            Turn(role="assistant", content=answer),
        )
    ]
    return turns, len(kept) < len(exchanges)


class _Span:
    def __init__(self, candidate: Candidate) -> None:
        self.path = candidate.path
        self.file_id = candidate.file_id
        self.start = candidate.line_start
        self.end = candidate.line_end
        self.rank = candidate.rank


def _merge(spans: list[_Span], files: dict[str, list[str]]) -> list[_Span]:
    """Join pieces of a file that overlap or are separated only by blank lines."""

    merged: list[_Span] = []
    for span in sorted(spans, key=lambda s: (s.file_id, s.start)):
        last = merged[-1] if merged else None
        if last is not None and last.file_id == span.file_id:
            between = files[span.file_id][last.end : span.start - 1]
            if span.start <= last.end + 1 or not any(line.strip() for line in between):
                last.end = max(last.end, span.end)
                last.rank = min(last.rank, span.rank)
                continue
        merged.append(span)
    return sorted(merged, key=lambda s: s.rank)


def build_context(
    *,
    settings: Settings,
    provider: Literal["subscription", "api"],
    candidates: list[Candidate],
    files: dict[str, str],
    history: list[tuple[str, str]],
    question: str,
) -> BuiltContext:
    """`files` holds the content of every candidate's file, by file id."""

    lines = {file_id: content.split("\n") for file_id, content in files.items()}
    budget = settings.evidence_max_tokens * CHARS_PER_TOKEN
    chosen: list[_Span] = []
    for candidate in candidates:
        budget -= len(candidate.content)
        # The best piece is always sent, even if it alone is over the budget.
        if chosen and budget < 0:
            break
        chosen.append(_Span(candidate))

    spans = _merge(chosen, lines)
    sources = [
        Source(
            label=f"S{number}",
            path=span.path,
            line_start=span.start,
            line_end=span.end,
            text="\n".join(lines[span.file_id][span.start - 1 : span.end]),
        )
        for number, span in enumerate(spans, 1)
    ]
    turns, trimmed = history_turns(history, settings.history_max_tokens)
    return BuiltContext(
        request=AnswerRequest(
            system=system_prompt(provider),
            sources=sources,
            history=turns,
            question=question,
        ),
        file_ids=[span.file_id for span in spans],
        history_trimmed=trimmed,
    )
